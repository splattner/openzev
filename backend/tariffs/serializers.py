from rest_framework import serializers
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from config.ui_notices import notice_data
from .display_pricing import TariffDisplaySummaries, build_tariff_display_summaries
from .dynamic.adapters import DynamicApiVersion
from .dynamic.diagnostics import normalize_fetch_diagnostics
from .dynamic.models import DynamicTariffSource
from .dynamic.services import tariff_has_dynamic_billing_evidence
from .importers.planner import CandidateStatus
from .models import (
    BillingMode, EnergyType, PeriodType,
    Tariff, TariffCategory, TariffPeriod, validate_month_list,
)
from .periods import has_window, is_catch_all, months_of, weekdays_of
from .errors import TariffValidationMixin, error_detail, model_validation_error
from .dynamic.protocol import BFE_MARKET_PRICE_UNAVAILABLE, V2_PRODUCT_REQUIRED


SUPPORTED_SOURCE_VERSIONS = [
    (value, label) for value, label in DynamicApiVersion.choices
    if value != DynamicApiVersion.BFE_MARKET_PRICE
]

TARIFF_CATEGORIES = [(value, label) for value, label in TariffCategory.choices if value != TariffCategory.OTHER]
DYNAMIC_PRICE_COVERAGE = ("complete", "partial", "unavailable")


class SupportedSourceVersionField(serializers.ChoiceField):
    """Explain why the reserved protocol cannot be selected."""

    def to_internal_value(self, data):
        if data == DynamicApiVersion.BFE_MARKET_PRICE:
            raise serializers.ValidationError(error_detail(*BFE_MARKET_PRICE_UNAVAILABLE))
        return super().to_internal_value(data)


class TariffPeriodSerializer(TariffValidationMixin, serializers.ModelSerializer):
    def _validate_flat_schedule(self, candidate, attrs):
        months, schedule = candidate.flat_schedule_key()
        if self.instance and self.instance.period_type == PeriodType.FLAT:
            original_months, original_schedule = self.instance.flat_schedule_key()
            if months == original_months and "months" in attrs:
                attrs["months"] = self.instance.months
            if schedule == original_schedule:
                if "weekdays" in attrs:
                    attrs["weekdays"] = self.instance.weekdays
                return

        # One inherited band allows one replacement price, even when the
        # submitted rows have been sorted differently for display.
        copies = self.context.get("copied_flat_schedules", {}).get((months, schedule))
        if copies:
            attrs["months"], attrs["weekdays"] = copies.popleft()
            return
        candidate.validate_flat_schedule()

    def _reject_ambiguous_catch_all(self, candidate, siblings):
        """A band takes both times or neither, and only one may take neither.

        A band without a window prices every hour the windowed bands of its
        months leave open (``periods.resolve_band``), so two of them on the
        same month and weekday would be ambiguous.
        """
        if candidate.period_type == PeriodType.FLAT:
            return
        if (candidate.time_from is None) != (candidate.time_to is None):
            missing = "time_to" if candidate.time_to is None else "time_from"
            raise serializers.ValidationError({
                missing: (
                    error_detail("A band takes both a start and an end time, or neither: "
                    "without times it prices all other hours.", "band_time_pair")
                )
            })
        if has_window(candidate) or not is_catch_all(candidate):
            return

        for sibling in siblings:
            if not is_catch_all(sibling):
                continue
            shared = months_of(candidate) & months_of(sibling)
            if shared and weekdays_of(candidate) & weekdays_of(sibling):
                raise serializers.ValidationError({
                    "time_from": (
                        error_detail("Only one band without a time window can apply in months "
                        f"{','.join(str(month) for month in sorted(shared))}: it prices all "
                        "hours the other bands leave open. Give one of them a time "
                        "window or different months.", "catch_all_conflict", months=sorted(shared))
                    )
                })

    def validate(self, attrs):
        tariff = attrs.get("tariff") or getattr(self.instance, "tariff", None)
        self.validate_parent(attrs, tariff)
        return attrs

    def validate_parent(self, attrs, tariff, siblings=None):
        """Check a band against its tariff and the bands already beside it.

        ``siblings`` replaces the stored bands of ``tariff`` when the tariff is
        not saved yet (creating a tariff together with its bands).
        """
        if tariff is not None and getattr(tariff, "dynamic_source_id", None):
            raise serializers.ValidationError(
                error_detail(
                    "A tariff priced from a fetched series cannot carry price bands.",
                    "dynamic_bands",
                )
            )
        if tariff and tariff.billing_mode not in (BillingMode.ENERGY, BillingMode.PERCENTAGE_OF_ENERGY):
            raise serializers.ValidationError(
                error_detail(
                    "Tariff periods are only supported for energy-based tariffs.",
                    "bands_energy_only",
                )
            )
        if tariff:
            def current(name, default=None):
                return attrs.get(name, getattr(self.instance, name, default))

            flat = current("period_type", PeriodType.FLAT) == PeriodType.FLAT
            if self.instance and flat != (self.instance.period_type == PeriodType.FLAT):
                # Hours and weekdays do not carry over between flat and timed bands.
                attrs.setdefault("time_from", None)
                attrs.setdefault("time_to", None)
                attrs.setdefault("weekdays", "")

            candidate = TariffPeriod(
                tariff=tariff,
                period_type=current("period_type", PeriodType.FLAT),
                months=current("months", ""),
                weekdays=current("weekdays", ""),
                time_from=current("time_from"),
                time_to=current("time_to"),
                price_chf_per_kwh=current("price_chf_per_kwh"),
                percentage=current("percentage"),
            )
            if siblings is None:
                siblings = tariff.periods.all()
                if self.instance is not None:
                    siblings = siblings.exclude(pk=self.instance.pk)
            if "months" not in attrs:
                try:
                    validate_month_list(candidate.months)
                except DjangoValidationError as exc:
                    raise model_validation_error(DjangoValidationError({"months": exc})) from exc
            try:
                candidate.validate_flat_timed_conflict(siblings)
                self._reject_ambiguous_catch_all(candidate, siblings)
                candidate.validate_band_fields()
                if flat:
                    self._validate_flat_schedule(candidate, attrs)
            except DjangoValidationError as exc:
                raise model_validation_error(exc) from exc

    class Meta:
        model = TariffPeriod
        fields = "__all__"
        read_only_fields = ["id"]


class InitialTariffPeriodSerializer(TariffPeriodSerializer):
    """A band sent along with a new tariff: same fields, no tariff or id."""

    class Meta:
        model = TariffPeriod
        fields = [
            "period_type", "label", "price_chf_per_kwh", "percentage",
            "time_from", "time_to", "weekdays", "months",
        ]


class DynamicPriceSummarySerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=DYNAMIC_PRICE_COVERAGE)
    average_chf_per_kwh = serializers.CharField(allow_null=True)
    reference_from = serializers.DateField(allow_null=True)
    reference_to = serializers.DateField(allow_null=True)
    quarter = serializers.CharField(allow_null=True, help_text="Zurich quarter for statutory premium tariffs, e.g. 2027-Q1.")
    premium_chf_per_kwh = serializers.CharField(allow_null=True, help_text="Quarterly premium included in the average.")


class FixedShareSummarySerializer(serializers.Serializer):
    price_chf_per_kwh = serializers.CharField(allow_null=True)
    reference_date = serializers.DateField()


class PercentageBaseSummarySerializer(serializers.Serializer):
    price_chf_per_kwh = serializers.CharField(allow_null=True)
    dynamic_status = serializers.ChoiceField(choices=DYNAMIC_PRICE_COVERAGE, allow_null=True)
    reference_date = serializers.DateField()


def apply_tariff_changes(tariff: Tariff, changes: dict) -> None:
    """A different quarterly reference needs an explicit minimum for its technology."""
    reference = changes.get("rmp_source")
    if reference and reference.pk != tariff.rmp_source_id:
        tariff.minimum_price_chf_per_kwh = None
    for field, value in changes.items():
        setattr(tariff, field, value)


class TariffSerializer(TariffValidationMixin, serializers.ModelSerializer):
    periods = TariffPeriodSerializer(many=True, read_only=True)
    dynamic_price_summary = serializers.SerializerMethodField()
    percentage_base_summary = serializers.SerializerMethodField()
    fixed_share_summary = serializers.SerializerMethodField()
    confirmed_months = serializers.SerializerMethodField()
    demand_rate_locked = serializers.BooleanField(read_only=True)

    def get_confirmed_months(self, obj) -> list[str]:
        return sorted(key for key, row in obj.demand_months.items() if row.get("digest"))

    # A tariff may start without bands. Readiness flags missing coverage.
    initial_percentage = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=0, write_only=True, required=False,
        help_text="Create one flat band. Only valid for `percentage_of_energy` tariffs.",
    )

    initial_periods = InitialTariffPeriodSerializer(
        many=True, write_only=True, required=False, allow_empty=False,
        help_text="Initial bands for static energy tariffs only. Band errors follow the input order.",
    )

    def _display_summaries(self, obj) -> TariffDisplaySummaries:
        """A supplied batch must cover every tariff version being serialized."""
        batch = self.context.get("display_summaries")
        if batch is not None:
            return batch

        return build_tariff_display_summaries([obj], as_of=timezone.localdate(), partial=True)

    @extend_schema_field(FixedShareSummarySerializer(allow_null=True))
    def get_fixed_share_summary(self, obj):
        if obj.billing_mode == BillingMode.FIXED_SHARE:
            return self._display_summaries(obj).fixed_shares[obj.pk]
        return None

    @extend_schema_field(PercentageBaseSummarySerializer(allow_null=True))
    def get_percentage_base_summary(self, obj):
        if obj.billing_mode != BillingMode.PERCENTAGE_OF_ENERGY:
            return None
        return self._display_summaries(obj).percentage_bases[obj.pk].as_dict()

    @extend_schema_field(DynamicPriceSummarySerializer(allow_null=True))
    def get_dynamic_price_summary(self, obj):
        if not obj.dynamic_source_id:
            return None
        return self._display_summaries(obj).dynamic_prices[obj.pk].as_dict()

    def _raise_validation_error_from_model(self, exc: DjangoValidationError):
        raise model_validation_error(exc) from exc

    def validate(self, attrs):
        # Keep the existing billed-tariff workflow guard. Frozen invoice
        # provenance independently protects prices if tariff metadata changes.
        if self.instance is not None and "dynamic_source" in attrs:
            new_source = attrs["dynamic_source"]
            new_source_id = new_source.pk if new_source is not None else None
            if new_source_id and self.instance.periods.exists():
                raise serializers.ValidationError(
                    {
                        "dynamic_source": (
                            error_detail(
                                "Remove this tariff's price bands before linking a fetched series.",
                                "remove_bands_for_source",
                            )
                        )
                    }
                )
            if (
                self.instance.dynamic_source_id
                and new_source_id != self.instance.dynamic_source_id
                and tariff_has_dynamic_billing_evidence(
                    zev_id=self.instance.zev_id, valid_from=self.instance.valid_from,
                    valid_to=self.instance.valid_to,
                    dynamic_source_id=self.instance.dynamic_source_id,
                )
            ):
                raise serializers.ValidationError(
                    {
                        "dynamic_source": (
                            error_detail(
                                "This tariff priced a non-cancelled invoice from its current "
                                "dynamic source. Create a new tariff version to change its price source.",
                                "billed_source_change",
                            )
                        )
                    }
                )

        if self.instance is not None and self.instance.rmp_source_id and "rmp_source" in attrs:
            source = attrs["rmp_source"]
            if self.instance.rmp_source_id != getattr(source, "pk", None) and tariff_has_dynamic_billing_evidence(
                zev_id=self.instance.zev_id, valid_from=self.instance.valid_from,
                valid_to=self.instance.valid_to, dynamic_source_id=self.instance.rmp_source_id,
            ):
                raise serializers.ValidationError({"rmp_source": error_detail(
                    "This tariff used its reference price source on an invoice. Create a new tariff version to change it.",
                    "billed_source_change",
                )})

        billing_mode = attrs.get("billing_mode") or getattr(self.instance, "billing_mode", BillingMode.ENERGY)
        energy_type = attrs.get("energy_type") if "energy_type" in attrs else getattr(self.instance, "energy_type", None)
        fixed_price_chf = attrs.get("fixed_price_chf") if "fixed_price_chf" in attrs else getattr(self.instance, "fixed_price_chf", None)
        dynamic_source = attrs.get("dynamic_source") if "dynamic_source" in attrs else getattr(self.instance, "dynamic_source_id", None)

        if "initial_periods" in attrs:
            if self.instance is not None:
                raise serializers.ValidationError(
                    {
                        "initial_periods": error_detail(
                            "Add bands from the tariff's own page to change an existing tariff.",
                            "edit_existing_bands",
                        )
                    }
                )
            if billing_mode != BillingMode.ENERGY or dynamic_source:
                raise serializers.ValidationError(
                    {
                        "initial_periods": error_detail(
                            "Only a static energy tariff takes initial bands.",
                            "initial_bands",
                        )
                    }
                )

        if "initial_percentage" in attrs:
            if self.instance is not None:
                raise serializers.ValidationError(
                    {
                        "initial_percentage": error_detail(
                            "Add bands from the tariff's own page to change an existing tariff.",
                            "edit_existing_bands",
                        )
                    }
                )
            if billing_mode != BillingMode.PERCENTAGE_OF_ENERGY:
                raise serializers.ValidationError(
                    {
                        "initial_percentage": error_detail(
                            "Only a percentage-of-energy tariff takes an initial percentage.",
                            "percentage_mode_only",
                        )
                    }
                )

        if billing_mode == BillingMode.ENERGY:
            if not energy_type:
                raise serializers.ValidationError(
                    {
                        "energy_type": error_detail(
                            "Energy tariffs require an energy type.",
                            "energy_type_required",
                        )
                    }
                )
            attrs["fixed_price_chf"] = None
            if energy_type != EnergyType.FEED_IN or not dynamic_source:
                attrs["minimum_price_chf_per_kwh"] = None

        elif billing_mode == BillingMode.PERCENTAGE_OF_ENERGY:
            if not energy_type:
                raise serializers.ValidationError(
                    {
                        "energy_type": error_detail(
                            "Percentage-of-energy tariffs require an energy type.",
                            "energy_type_required",
                        )
                    }
                )
            attrs["fixed_price_chf"] = None
            attrs["minimum_price_chf_per_kwh"] = None

        elif billing_mode == BillingMode.DEMAND:
            if self.initial_data.get("periods") or "demand_months" in self.initial_data or "published_power" in self.initial_data:
                raise serializers.ValidationError({"billing_mode": error_detail(
                    "Use the monthly demand confirmation.", "demand_mode",
                )})
        elif billing_mode == BillingMode.FIXED_SHARE:
            if self.initial_data.get("periods"):
                raise serializers.ValidationError({"periods": error_detail(
                    "Fixed share has no bands.", "bands_energy_only",
                )})
        else:
            # Fixed-fee billing modes
            if fixed_price_chf in (None, ""):
                raise serializers.ValidationError(
                    {
                        "fixed_price_chf": error_detail(
                            "Fixed-fee tariffs require a price.", "fixed_price_required"
                        )
                    }
                )
            attrs["energy_type"] = None
            attrs["minimum_price_chf_per_kwh"] = None

        if "initial_periods" in attrs:
            self._validate_initial_periods(attrs)

        return attrs

    def _validate_initial_periods(self, attrs):
        tariff = Tariff(**{key: value for key, value in attrs.items() if key != "initial_periods"})
        validator = self.fields["initial_periods"].child
        siblings = []
        errors = []
        for band in attrs["initial_periods"]:
            try:
                validator.validate_parent(band, tariff, siblings)
                errors.append({})
            except serializers.ValidationError as exc:
                errors.append(serializers.as_serializer_error(exc))
            siblings.append(TariffPeriod(tariff=tariff, **band))
        if any(errors):
            raise serializers.ValidationError({"initial_periods": errors})

    def create(self, validated_data):
        initial_percentage = validated_data.pop("initial_percentage", None)
        initial_periods = validated_data.pop("initial_periods", [])
        tariff = Tariff(**validated_data)
        with transaction.atomic():
            self._save_model(tariff)
            for band in initial_periods:
                TariffPeriod.objects.create(tariff=tariff, **band)
            if initial_percentage is not None:
                TariffPeriod.objects.create(
                    tariff=tariff, period_type=PeriodType.FLAT, percentage=initial_percentage,
                )
        return tariff

    def update(self, instance, validated_data):
        # Never carry an earlier declaration into a changed tariff through PATCH.
        instance.feed_in_settlement_confirmed = False
        apply_tariff_changes(instance, validated_data)
        self._save_model(instance)
        return instance

    def _save_model(self, tariff):
        # Tariff.save() validates under the tariff lock, so a tariff saved
        # concurrently is part of the check; its refusal is a 400 like any other.
        try:
            tariff.save()
        except DjangoValidationError as exc:
            self._raise_validation_error_from_model(exc)

    class Meta:
        model = Tariff
        exclude = ["demand_months", "published_power"]
        extra_kwargs = {
            "feed_in_settlement_confirmed": {
                "help_text": Tariff._meta.get_field("feed_in_settlement_confirmed").help_text
                + " Reconfirm on every premium tariff write, including edits that omit the pricing mode.",
            },
        }
        # Provenance is the importer's record of where a tariff came from;
        # a client that could set it could fake a series match.
        read_only_fields = [
            "id", "created_at", "updated_at", "source_component", "source_series_name",
        ]


class TariffUpdateSerializer(TariffSerializer):
    """Update a tariff without replacing its bands."""

    initial_percentage = None
    initial_periods = None


class TariffGapSerializer(serializers.Serializer):
    start = serializers.DateField()
    end = serializers.DateField()


class TariffSeriesSerializer(serializers.Serializer):
    zev = serializers.UUIDField()
    name = serializers.CharField()
    category = serializers.ChoiceField(choices=TARIFF_CATEGORIES)
    billing_mode = serializers.ChoiceField(choices=BillingMode.choices)
    energy_type = serializers.ChoiceField(choices=EnergyType.choices, allow_null=True, allow_blank=True)
    version_count = serializers.IntegerField()
    active_version_id = serializers.UUIDField(allow_null=True, help_text="Null when no version covers today.")
    gaps = TariffGapSerializer(many=True)
    versions = TariffSerializer(many=True)


# ── VSE/AES tariff import ────────────────────────────────────────────────────
#
# Read-only serializers describing what the importer *would* create. They are
# hand-written rather than derived from ``Tariff`` because a candidate is not a
# tariff yet: it carries a status, warnings and provenance that only exist
# while the user is deciding, and none of which belong on the model.


class VseTariffImportPreviewRequestSerializer(TariffValidationMixin, serializers.Serializer):
    zev = serializers.UUIDField()
    url = serializers.URLField(max_length=500, required=False, allow_blank=True)


class VseTariffImportSelectionSerializer(TariffValidationMixin, serializers.Serializer):
    """One ticked row: which candidate, and how the user chose to bill it."""

    key = serializers.CharField(max_length=300)
    #: Validated against the candidate's own ``billing_mode_options`` rather
    #: than against ``BillingMode`` at large, so the preview and the write path
    #: allow exactly the same set. Omitted means the proposed mode.
    billing_mode = serializers.CharField(max_length=40, required=False, allow_null=True)
    dynamic_tariff_name = serializers.CharField(max_length=120, required=False, allow_blank=True)


class VseTariffImportApplyRequestSerializer(TariffValidationMixin, serializers.Serializer):
    zev = serializers.UUIDField()
    url = serializers.URLField(max_length=500, required=False, allow_blank=True)
    selections = VseTariffImportSelectionSerializer(many=True, allow_empty=False)
    #: The digest the preview returned. The document is fetched again on apply
    #: rather than trusting tariff data sent by the client, so this is what
    #: proves the user is confirming the document they actually looked at.
    document_digest = serializers.CharField(max_length=64)
    remember_url = serializers.BooleanField(required=False, default=True)


class VseTariffPeriodPreviewSerializer(serializers.Serializer):
    period_type = serializers.ChoiceField(choices=PeriodType.choices)
    price_chf_per_kwh = serializers.DecimalField(max_digits=8, decimal_places=5)
    time_from = serializers.TimeField(allow_null=True)
    time_to = serializers.TimeField(allow_null=True)
    weekdays = serializers.CharField(allow_blank=True)
    months = serializers.CharField(allow_blank=True)


class UiNoticeSerializer(serializers.Serializer):
    code = serializers.CharField()
    params = serializers.DictField()


@extend_schema_field(UiNoticeSerializer(allow_null=True))
class NoticeField(serializers.Field):
    """The ``{code, params}`` a ``UiNotice`` in ``source`` carries; ``None`` for plain text."""

    def __init__(self, **kwargs):
        super().__init__(read_only=True, **kwargs)

    def to_representation(self, value):
        return notice_data(value)


def notice_list(source, **kwargs):
    return serializers.ListField(child=NoticeField(), source=source, read_only=True, **kwargs)


class VseTariffCandidateSerializer(serializers.Serializer):
    key = serializers.CharField()
    name = serializers.CharField()
    category = serializers.ChoiceField(choices=TARIFF_CATEGORIES)
    billing_mode = serializers.CharField()
    #: Alternatives the user may pick in the preview; empty when there is
    #: nothing to choose.
    billing_mode_options = serializers.ListField(child=serializers.CharField())
    energy_type = serializers.CharField(allow_null=True)
    fixed_price_chf = serializers.DecimalField(max_digits=10, decimal_places=2, allow_null=True)
    price_chf_per_kw = serializers.DecimalField(max_digits=10, decimal_places=5, allow_null=True, required=False)
    published_power = serializers.JSONField(required=False)
    valid_from = serializers.DateField()
    valid_to = serializers.DateField(allow_null=True)
    notes = serializers.CharField(allow_blank=True)
    periods = VseTariffPeriodPreviewSerializer(many=True)

    source_tariff_name = serializers.CharField(allow_blank=True)
    source_tariff_type = serializers.CharField(allow_blank=True)
    source_customer_type = serializers.CharField(allow_blank=True)
    source_voltage_level = serializers.IntegerField(allow_null=True)
    standard_basegroup = serializers.BooleanField()
    unrestricted_rate = serializers.BooleanField()

    #: Set only for a dynamic-tariff candidate — the URL its price would be
    #: fetched from. Blank for every static candidate.
    dynamic_url = serializers.CharField(allow_blank=True)

    #: ``new`` / ``new_version`` / ``duplicate`` / ``conflict`` / ``unsupported``
    #: Where the row actually lands: the existing series' name when it was
    #: matched on provenance and renamed since, otherwise the same as ``name``.
    series_name = serializers.CharField()
    status = serializers.ChoiceField(choices=CandidateStatus.choices)
    detail = serializers.CharField(allow_blank=True)
    detail_diagnostic = NoticeField(source="detail")
    warnings = serializers.ListField(child=serializers.CharField())
    warning_diagnostics = notice_list("warnings")
    recommended = serializers.BooleanField()
    effective_valid_to = serializers.DateField(allow_null=True)


class VseTariffImportErrorSerializer(serializers.Serializer):
    tariff = serializers.CharField()
    error = serializers.CharField()
    error_diagnostic = NoticeField(source="error")


class ElcomReferenceSerializer(serializers.Serializer):
    year = serializers.IntegerField()
    category = serializers.CharField()
    annual_kwh = serializers.IntegerField()
    reference_rp_per_kwh = serializers.DecimalField(max_digits=8, decimal_places=3)
    aidfee_rp_per_kwh = serializers.DecimalField(max_digits=8, decimal_places=3)
    charge_rp_per_kwh = serializers.DecimalField(max_digits=8, decimal_places=3)


class VseTariffImportPreviewSerializer(serializers.Serializer):
    dso_name = serializers.CharField()
    dso_number = serializers.IntegerField(allow_null=True)
    source_url = serializers.CharField()
    document_digest = serializers.CharField()
    candidates = VseTariffCandidateSerializer(many=True)
    elcom_references = ElcomReferenceSerializer(many=True)
    errors = VseTariffImportErrorSerializer(many=True)


class VseTariffImportCreatedSerializer(serializers.Serializer):
    name = serializers.CharField()
    category = serializers.ChoiceField(choices=TARIFF_CATEGORIES)
    billing_mode = serializers.CharField()
    valid_from = serializers.DateField()
    valid_to = serializers.DateField(allow_null=True)
    #: Whether this tariff was linked to a dynamic price source.
    dynamic = serializers.BooleanField()
    #: Units a newly probed dynamic source publishes but cannot bill (a
    #: demand charge, a fixed fee beside the requested energy component).
    #: Empty when not dynamic, or when the source was reused unprobed.
    dynamic_source_warnings = serializers.ListField(
        child=serializers.CharField(), read_only=True, default=list
    )
    dynamic_source_warning_diagnostics = notice_list("dynamic_source_warnings", default=list)


class VseTariffImportSkippedSerializer(serializers.Serializer):
    name = serializers.CharField()
    reason = serializers.CharField()
    reason_diagnostic = NoticeField(source="reason")


class VseTariffImportAppliedErrorSerializer(serializers.Serializer):
    name = serializers.CharField()
    error = serializers.CharField()
    error_diagnostic = NoticeField(source="error")


class VseTariffImportResultSerializer(serializers.Serializer):
    created = VseTariffImportCreatedSerializer(many=True)
    skipped = VseTariffImportSkippedSerializer(many=True)
    errors = VseTariffImportAppliedErrorSerializer(many=True)


class DynamicTariffSourceSerializer(serializers.ModelSerializer):
    """Public configuration and operational summary for a shared source."""

    point_count = serializers.IntegerField(read_only=True, default=0)
    linked_tariff_count = serializers.IntegerField(read_only=True, default=0)
    linked_zev_count = serializers.IntegerField(read_only=True, default=0)
    supports_backfill = serializers.BooleanField(read_only=True)
    last_fetch_diagnostics = serializers.SerializerMethodField()
    aggregated_tariff_types = serializers.SerializerMethodField()

    @extend_schema_field(UiNoticeSerializer(many=True))
    def get_last_fetch_diagnostics(self, obj):
        return normalize_fetch_diagnostics(obj.last_fetch_diagnostics)

    def get_aggregated_tariff_types(self, obj):
        from .dynamic.components import aggregated_tariff_types

        return list(aggregated_tariff_types(obj.api_version, obj.tariff_type))

    class Meta:
        model = DynamicTariffSource
        fields = [
            "id", "label", "url", "api_version", "tariff_type", "tariff_name", "enabled",
            "last_fetch_status", "last_fetch_at", "last_success_at", "last_fetch_error", "last_fetch_diagnostics",
            "covers_from", "covers_to", "recovery_from", "point_count", "linked_tariff_count", "linked_zev_count",
            "supports_backfill", "empty_on_not_found", "aggregated_tariff_types", "created_at", "updated_at",
        ]
        read_only_fields = fields


class DynamicTariffSourceWriteSerializer(TariffValidationMixin, serializers.ModelSerializer):
    """Configuration accepted for manual source creation and admin correction."""

    api_version = SupportedSourceVersionField(
        choices=SUPPORTED_SOURCE_VERSIONS
    )
    tariff_name = serializers.CharField(
        max_length=120, required=False, allow_blank=True, default=""
    )

    class Meta:
        model = DynamicTariffSource
        fields = ["label", "url", "api_version", "tariff_type", "tariff_name", "enabled"]
        # The API deliberately treats the model's natural-key collision as
        # reuse, so let the service resolve it instead of returning a 400.
        validators = []

    def validate(self, attrs):
        if self.instance is not None:
            changed_identity = [
                field for field in ("url", "api_version", "tariff_type", "tariff_name")
                if field in attrs and attrs[field] != getattr(self.instance, field)
            ]
            if changed_identity:
                raise serializers.ValidationError(
                    {
                        field: error_detail(
                            "Create a replacement source to change its URL, API version, type or product.",
                            "source_identity",
                        )
                        for field in changed_identity
                    }
                )
            if (self.instance.api_version == DynamicApiVersion.V2_0_0
                    and not self.instance.tariff_name.strip()
                    and attrs.get("enabled", self.instance.enabled)):
                raise serializers.ValidationError(
                    {
                        "tariff_name": error_detail(
                            V2_PRODUCT_REQUIRED, "product_required"
                        )
                    }
                )
        return attrs


class DynamicSourceDiscoverySerializer(TariffValidationMixin, serializers.Serializer):
    url = serializers.URLField(max_length=500)
    api_version = SupportedSourceVersionField(
        choices=SUPPORTED_SOURCE_VERSIONS, required=False, allow_null=True
    )


class DynamicPriceHistoryQuerySerializer(TariffValidationMixin, serializers.Serializer):
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)

    def validate(self, attrs):
        date_from = attrs.get("date_from")
        date_to = attrs.get("date_to")
        if date_from and date_to and date_from > date_to:
            raise serializers.ValidationError(
                {
                    "date_to": error_detail(
                        "date_to must be on or after date_from.", "date_range"
                    )
                }
            )
        # The day-count cap depends on the source's resolution — a quarterly
        # BFE point covers ~91 days, so it belongs in the view, which has the
        # source; this serializer only checks the shape of the query itself.
        return attrs


class DynamicSourceFetchSerializer(serializers.Serializer):
    backfill = serializers.BooleanField(required=False, default=False)


class DynamicSourceConfirmationSerializer(TariffValidationMixin, serializers.Serializer):
    """Exact source-label confirmation, with an optional audited reason."""

    confirmation = serializers.CharField(max_length=200)
    reason = serializers.CharField(
        max_length=500, required=False, allow_blank=True, default="", trim_whitespace=True,
    )


class TariffProgressionQuerySerializer(serializers.Serializer):
    """Query of ``GET /tariffs/tariffs/progression/`` (SPEC-2026-tariff-progression §6).

    ``from``/``to`` are Python keywords, so the view maps them to
    ``date_from``/``date_to`` before validating.
    """

    zev_id = serializers.UUIDField()
    energy_type = serializers.ChoiceField(choices=EnergyType.choices)
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)

    def validate(self, attrs):
        date_from, date_to = attrs.get("date_from"), attrs.get("date_to")
        if date_from and date_to and date_from > date_to:
            raise serializers.ValidationError({"from": "from must be on or before to."})
        return attrs
