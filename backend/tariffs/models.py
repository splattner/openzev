import calendar
import uuid
from itertools import pairwise
from datetime import date
from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import connection, models, transaction
from django.db.models import Q
from zev.models import Zev

from allocation.validity import active_during

from .dynamic.models import DynamicTariffSource
from .dynamic.adapters import DynamicApiVersion
from .dynamic.bfe_rmp import PREMIUM_TECHNOLOGIES, is_quarterly_publication
from .dynamic.protocol import V2_PRODUCT_REQUIRED
from .periods import ALL_MONTHS, ALL_WEEKDAYS, format_number_list, hhmm, parse_number_list
from .series import SERIES_FIELDS
from .model_errors import model_error


def lock_tariff_writes(zev_id, *, key_share_held=False):
    """Serialize overlap checks without holding the invoice counter lock (ADR 0038)."""
    if zev_id and connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            if not key_share_held:
                cursor.execute('SELECT id FROM zev_zev WHERE id = %s FOR KEY SHARE', [zev_id])
                row = cursor.fetchone()
                if not row:
                    return
                zev_id = row[0]
            cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [f"tariffs:{zev_id}"])


PRICE_FEED_NAMESPACE = "ozp"


class PriceFeedToken(models.Model):
    """A tariff-only credential tied to one community and its creator's access."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="price_feed_tokens")
    zev = models.ForeignKey(Zev, on_delete=models.CASCADE, related_name="price_feed_tokens")
    participant = models.ForeignKey(
        "zev.Participant", on_delete=models.CASCADE, null=True, blank=True, related_name="price_feed_tokens",
    )
    prefix = models.CharField(max_length=16, unique=True)
    hashed_key = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "id"]

    def clean(self):
        if self.participant_id and (
            self.participant.zev_id != self.zev_id or self.participant.user_id != self.created_by_id
        ):
            raise ValidationError({"participant": "Choose your own participant in this ZEV."})


class EnergyType(models.TextChoices):
    LOCAL = "local", "Local (Solar/ZEV)"
    GRID = "grid", "Grid (Netzstrom)"
    FEED_IN = "feed_in", "Feed-in (Einspeisung)"


class FeedInPricingMode(models.TextChoices):
    FLOOR = "floor", "Contractual floor"
    STATUTORY_PREMIUM = "statutory_premium", "Statutory quarterly premium"


class FeedInRole(models.TextChoices):
    """Whether a feed-in tariff pays for the energy itself or is a supplement such as HKN."""

    BASE = "base", "Base remuneration"
    ADD_ON = "add_on", "Add-on"


class TariffCategory(models.TextChoices):
    ENERGY = "energy", "Energy"
    GRID_FEES = "grid_fees", "Grid Fees"
    LEVIES = "levies", "Levies"
    METERING = "metering", "Metering Tariff"
    # Invoice lines only: a ``Charge`` (#924) is billed under this category.
    # ``Tariff.clean`` refuses it, because the choices are shared with
    # ``InvoiceItem.tariff_category``.
    OTHER = "other", "Other"


class BillingMode(models.TextChoices):
    ENERGY = "energy", "By energy"
    PERCENTAGE_OF_ENERGY = "percentage_of_energy", "Percentage of energy tariffs"
    FIXED_SHARE = "fixed_share", "Fixed producer share"
    DEMAND = "demand", "Monthly connection demand"
    MONTHLY_FEE = "monthly_fee", "Monthly fee"
    YEARLY_FEE = "yearly_fee", "Yearly fee"
    PER_METERING_POINT_MONTHLY_FEE = "per_metering_point_monthly_fee", "Per metering point monthly fee"
    PER_METERING_POINT_YEARLY_FEE = "per_metering_point_yearly_fee", "Per metering point yearly fee"
    # For the two shared modes ``fixed_price_chf`` is the amount the *community*
    # pays per month (or per year), not the amount each participant pays: it is
    # divided by the number of participants active in each billed month.
    SHARED_MONTHLY_FEE = "shared_monthly_fee", "Shared monthly fee (split across participants)"
    SHARED_YEARLY_FEE = "shared_yearly_fee", "Shared yearly fee (split across participants)"


ENERGY_BILLING_MODES = (BillingMode.ENERGY, BillingMode.PERCENTAGE_OF_ENERGY, BillingMode.FIXED_SHARE)


class PeriodType(models.TextChoices):
    FLAT = "flat", "Flat rate (all hours)"
    HIGH = "high", "High tariff (HT)"
    LOW = "low", "Low tariff (NT)"
    # HT and NT name the two bands a Swiss tariff traditionally has, and every
    # consumer that looks a band up by name is written around that pair. A
    # tariff with three or more prices has no such names — the VSE/AES standard
    # does not label its bands at all — so those bands are simply BAND, told
    # apart by their window and their optional label.
    BAND = "band", "Time band"


class SplitKey(models.TextChoices):
    """Which denominator a SHARED_* fee uses.

    Read only for SHARED_MONTHLY_FEE / SHARED_YEARLY_FEE; ignored by every
    other billing mode. Does not apply to community metering points, which
    always allocate by Participant.allocation_weight.
    """

    EQUAL = "equal", "Equal (headcount)"
    WEIGHT = "weight", "Weight"


def _validate_number_list(value: str, *, low: int, high: int, label: str) -> None:
    """Reject invalid weekdays or months before invoice generation."""
    if not value:
        return
    for part in value.split(","):
        part = part.strip()
        if not part.isdecimal() or not (low <= int(part) <= high):
            raise ValidationError(
                f"{label} must be comma-separated numbers between {low} and {high}, "
                f"or blank for all of them. Got {value!r}.",
                code=f"invalid_{label.lower()}",
            )


def validate_weekday_list(value: str) -> None:
    _validate_number_list(value, low=0, high=6, label="Weekdays")


def validate_month_list(value: str) -> None:
    _validate_number_list(value, low=1, high=12, label="Months")


class SourceComponent(models.TextChoices):
    """Which price of a published tariff entry a tariff was imported from.

    One entry in an Art. 7b document carries several prices, and each becomes
    its own openZEV tariff because ``Tariff`` holds a single ``billing_mode``.
    Which one a tariff came from was previously recorded only as a suffix on
    its name — a derived string that a rename, on either side, silently
    detaches from the component it names.
    """

    POWER = "power", "Demand (Leistungspreis)"
    BASE = "base", "Base price (Grundpreis)"
    ENERGY = "energy", "Energy price (Arbeitspreis)"


# Which energy a dynamic series prices, per VSE tariff type. Only ``feed_in``
# runs the other way — it pays the community for what it exported — and getting
# that backwards would credit a consumer or bill a producer, so it is checked
# rather than trusted. The category is deliberately *not* constrained the same
# way: whether an operator's grid series is filed under grid fees or levies is
# a presentation choice that changes no number, and ``docs/specs/
# 2026-09-vse-tariff-import.md`` §5.1 already documents the conventional
# mapping for people who want to follow it.
ENERGY_TYPE_BY_DYNAMIC_TARIFF_TYPE = {
    "electricity": EnergyType.GRID,
    "grid": EnergyType.GRID,
    "metering": EnergyType.GRID,
    "national_fees": EnergyType.GRID,
    "integrated": EnergyType.GRID,
    "dso": EnergyType.GRID,
    "dso_complete": EnergyType.GRID,
    "integrated_complete": EnergyType.GRID,
    "regional_fees": EnergyType.GRID,
    "feed_in": EnergyType.FEED_IN,
}


class Tariff(models.Model):
    """Tariff definition for a ZEV with a validity period."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    zev = models.ForeignKey(Zev, on_delete=models.CASCADE, related_name="tariffs")
    name = models.CharField(max_length=200)
    category = models.CharField(max_length=20, choices=TariffCategory.choices, default=TariffCategory.ENERGY)
    billing_mode = models.CharField(max_length=40, choices=BillingMode.choices, default=BillingMode.ENERGY)
    energy_type = models.CharField(max_length=20, choices=EnergyType.choices, null=True, blank=True)
    fixed_price_chf = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    price_chf_per_kw = models.DecimalField(max_digits=10, decimal_places=5, null=True, blank=True)
    published_power = models.JSONField(default=list, blank=True, editable=False)
    demand_months = models.JSONField(default=dict, blank=True, editable=False)
    producer_share_percent = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Producer share of the grid minus feed-in price gap, in percent.",
    )
    include_feed_in_add_ons = models.BooleanField(default=False)
    local_zero_floor = models.BooleanField(default=False)
    grid_price_cap_percent = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0.01")), MaxValueValidator(100)],
        help_text="Highest local price in percent of the grid price. Null means no cap.",
    )
    split_key = models.CharField(max_length=10, choices=SplitKey.choices, default=SplitKey.EQUAL)
    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)

    # Provenance, written by the Art. 7b importer and blank for everything
    # entered by hand. Together these identify the published component a tariff
    # came from, which is what lets next year's document append a version to a
    # series that has since been renamed instead of forking a second one.
    source_component = models.CharField(
        max_length=20, choices=SourceComponent.choices, blank=True, default="",
        help_text="Which price of the published entry this was imported from.",
    )
    source_series_name = models.CharField(
        max_length=200, blank=True, default="",
        help_text="The operator's own name for this component, before the name suffix.",
    )

    # Set when the price comes from an operator's time series instead of from
    # ``periods``. Deliberately *not* one of ``SERIES_FIELDS``: a series has to
    # be able to go static -> dynamic at a version boundary, which is exactly
    # what happens when an operator switches on 1 January. PROTECT because the
    # points behind an issued invoice are its audit trail.
    dynamic_source = models.ForeignKey(
        DynamicTariffSource, on_delete=models.PROTECT, null=True, blank=True,
        related_name="tariffs", help_text="Price series this tariff is billed from.",
    )
    feed_in_pricing_mode = models.CharField(
        max_length=20, choices=FeedInPricingMode.choices, default=FeedInPricingMode.FLOOR,
    )
    rmp_source = models.ForeignKey(
        DynamicTariffSource, on_delete=models.PROTECT, null=True, blank=True,
        related_name="premium_tariffs", help_text="Quarterly reference price for the feed-in premium.",
    )
    feed_in_settlement_confirmed = models.BooleanField(
        default=False,
        help_text="The grid operator pays the ZEV by agreement, all plants share the premium terms, "
                  "and the agreed allocation pays each producer only once.",
    )
    feed_in_role = models.CharField(max_length=10, choices=FeedInRole.choices, default=FeedInRole.BASE)
    # In floor mode, a floor under a fetched series, not a price of its own —
    # the greater of this and the fetched price is billed. Restricted to
    # feed-in: a floor on a grid series would leak into the percentage-of-energy
    # base every such tariff feeds (Art. 16 ceiling), which is not what a VNB's
    # "at least X" feed-in clause means.
    minimum_price_chf_per_kwh = models.DecimalField(
        max_digits=8, decimal_places=5, null=True, blank=True,
        help_text="Contractual floor or statutory minimum, according to the feed-in pricing mode.",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["zev", "category", "name", "-valid_from", "id"]

    @property
    def demand_rate_locked(self):
        return bool(self.demand_months or self.published_power)

    def clean(self):
        errors = {}

        if self.valid_to and self.valid_to < self.valid_from:
            errors["valid_to"] = model_error("valid_to must be on or after valid_from.", "date_range")

        if self.billing_mode in {BillingMode.ENERGY, BillingMode.PERCENTAGE_OF_ENERGY} and not self.energy_type:
            errors["energy_type"] = model_error(
                "Energy-based tariffs require an energy type.", "energy_type_required"
            )

        if self.billing_mode == BillingMode.DEMAND:
            if (
                self.category != TariffCategory.GRID_FEES or self.energy_type or self.dynamic_source_id
                or self.fixed_price_chf is not None or self.split_key != SplitKey.EQUAL
                or self.minimum_price_chf_per_kwh is not None or self.feed_in_settlement_confirmed
            ):
                errors["billing_mode"] = model_error("Demand requires a standalone grid fee.", "demand_mode")
            if self.price_chf_per_kw is None or self.price_chf_per_kw <= 0:
                errors["price_chf_per_kw"] = model_error("Enter a positive monthly rate.", "demand_rate")
            if self.valid_from and (
                self.valid_from.day != 1 or self.valid_to and
                self.valid_to.day != calendar.monthrange(self.valid_to.year, self.valid_to.month)[1]
            ):
                errors["valid_from"] = model_error("Use whole months for demand.", "demand_dates")
            if self.valid_from and self.zev_id:
                others = Tariff.objects.filter(zev_id=self.zev_id, billing_mode=BillingMode.DEMAND).exclude(pk=self.pk)
                if active_during(others, self.valid_from, self.valid_to or date.max).exists():
                    errors["valid_from"] = model_error("Another demand rate covers this month.", "demand_overlap")
            if self.valid_from and self.demand_months and any(
                key < self.valid_from.isoformat() or self.valid_to and key > self.valid_to.isoformat()
                for key in self.demand_months
            ):
                boundary = "valid_from" if min(self.demand_months) < self.valid_from.isoformat() else "valid_to"
                errors[boundary] = model_error("Keep the confirmed months in this version.", "demand_locked")
        elif self.price_chf_per_kw is not None or self.published_power or self.demand_months:
            errors["billing_mode"] = model_error("Only demand tariffs can have a kW rate.", "demand_mode")

        if self.billing_mode == BillingMode.FIXED_SHARE:
            if self.category != TariffCategory.ENERGY or self.energy_type != EnergyType.LOCAL:
                errors["billing_mode"] = model_error("Fixed share requires local energy.", "fixed_share_local_only")
            if self.producer_share_percent is None:
                errors["producer_share_percent"] = model_error("Enter the producer share.", "producer_share_required")
            if self.fixed_price_chf is not None:
                errors["fixed_price_chf"] = model_error("Remove the fixed price.", "fixed_share_price")
        elif (
            self.producer_share_percent is not None or self.include_feed_in_add_ons or self.local_zero_floor
            or self.grid_price_cap_percent is not None
        ):
            errors["billing_mode"] = model_error(
                "The producer share, feed-in supplement option, zero floor and price cap require fixed share pricing.",
                "fixed_share_only",
            )

        if self.category == TariffCategory.OTHER:
            errors["category"] = model_error(
                "Choose energy, grid fees, levies or metering. One-off costs are charges, not tariffs.",
                "category",
            )

        # Bands are priced per mode: an energy band carries a price, a
        # percentage band carries a percentage. A band of one mode is
        # meaningless under the other, so switching modes with bands already
        # attached has to be rejected rather than leave bands nobody can price.
        previous = None
        if not self._state.adding and self.pk:
            previous = Tariff.objects.only(
                "billing_mode", "zev_id", "dynamic_source_id", "feed_in_pricing_mode",
                "demand_months", "published_power", "price_chf_per_kw",
            ).filter(
                pk=self.pk,
            ).first()
            if previous and previous.billing_mode == BillingMode.DEMAND and (
                previous.zev_id != self.zev_id or self.billing_mode != BillingMode.DEMAND
                or previous.demand_rate_locked and previous.price_chf_per_kw != self.price_chf_per_kw
            ):
                errors["billing_mode"] = model_error("Keep the verified rate. Create a new version.", "demand_locked")
            if previous and previous.billing_mode != self.billing_mode and self.periods.exists():
                errors["billing_mode"] = model_error(
                    "Remove this tariff's bands before changing its billing mode.",
                    "remove_bands_for_mode",
                )

        if self.feed_in_pricing_mode != FeedInPricingMode.STATUTORY_PREMIUM:
            self.feed_in_settlement_confirmed = False

        for field, message in (
            self._dynamic_source_errors() | self._feed_in_premium_errors() | self._feed_in_role_errors()
        ).items():
            errors.setdefault(field, message)

        # Check eligibility when linking. Historical billing can still use stored prices.
        retained = (
            previous and previous.zev_id == self.zev_id and previous.dynamic_source_id == self.dynamic_source_id
            and (self.feed_in_pricing_mode == FeedInPricingMode.FLOOR
                 or previous.feed_in_pricing_mode == FeedInPricingMode.STATUTORY_PREMIUM)
        )
        if self.dynamic_source_id and not retained and DynamicTariffSource.objects.filter(
            pk=self.dynamic_source_id, api_version=DynamicApiVersion.BFE_MARKET_PRICE, enabled=False,
        ).exists():
            errors["dynamic_source"] = model_error(
                "Select an active BFE market price source.", "market_source_disabled",
            )

        if self.dynamic_source_id and not self._state.adding and self.periods.exists():
            errors.setdefault(
                "dynamic_source",
                model_error(
                    "A tariff priced from a fetched series cannot carry price bands.",
                    "dynamic_bands",
                ),
            )

        if self.minimum_price_chf_per_kwh is not None:
            if not self.dynamic_source_id:
                errors["minimum_price_chf_per_kwh"] = model_error(
                    "A minimum price only applies to a tariff priced from a fetched series.",
                    "minimum_dynamic",
                )
            elif self.energy_type != EnergyType.FEED_IN:
                errors["minimum_price_chf_per_kwh"] = (
                    model_error("A minimum price only applies to a feed-in tariff.", "minimum_feed_in")
                )

        # A ZEV legitimately carries several simultaneous per-kWh components in
        # one category — grid fees are Netznutzung *and* SDL, levies are the
        # Netzzuschlag *and* the cantonal charge — and the engine is built to
        # accumulate them into separate invoice lines. So overlapping windows
        # are only rejected here for tariffs sharing a *name*, which is the case that
        # is almost certainly a mistake: a new seasonal version created without
        # closing the previous one, which would double-bill every participant.
        if self.zev_id and self.name and self.valid_from:
            overlaps = active_during(
                Tariff.objects.exclude(pk=self.pk).filter(zev_id=self.zev_id, name=self.name),
                self.valid_from,
                self.valid_to or date.max,
            )
            if overlaps.exists():
                errors["valid_from"] = (
                    model_error(f'Another tariff named "{self.name}" in this ZEV already covers part of this '
                    "validity period. Close the previous one with a valid_to date, or give this "
                    "one a different name if both should apply at the same time.", "overlap", name=self.name)
                )

            # Tariffs sharing a name are versions of one another, so they must
            # agree on what the tariff *is*. Letting these drift would make the
            # series incoherent: comparing versions would compare a local-energy
            # rate against a grid fee, and the engine would bucket the same
            # "tariff" differently from one year to the next.
            sibling = Tariff.objects.exclude(pk=self.pk).filter(
                zev_id=self.zev_id, name=self.name
            ).first()
            if sibling is not None:
                for field in SERIES_FIELDS:
                    mine, theirs = getattr(self, field), getattr(sibling, field)
                    if mine != theirs:
                        errors[field] = (
                            model_error(f'Other versions of "{self.name}" in this ZEV use '
                            f"{field}={theirs!r}. Every version of a tariff must agree on its "
                            "category, billing mode, and energy type — use a different name to "
                            "create a separate tariff instead.", "series_identity", name=self.name)
                        )

        for field, message in self._base_feed_in_overlap_errors().items():
            errors.setdefault(field, message)

        if not errors and self.zev_id and self.valid_from:
            self._check_fixed_share_overlap()
        if errors:
            raise ValidationError(errors)

    def is_grid_component(self):
        return self.billing_mode == BillingMode.ENERGY and self.energy_type == EnergyType.GRID

    def is_local_energy_base(self):
        return (self.energy_type == EnergyType.LOCAL and self.category == TariffCategory.ENERGY
                and self.billing_mode in ENERGY_BILLING_MODES)

    def _check_fixed_share_overlap(self):
        """Check the days this write affects. Feed-in bases may still overlap outside fixed share."""
        if not (self.is_local_energy_base() or self.is_feed_in_base()):
            return
        others = active_during(
            Tariff.objects.filter(zev_id=self.zev_id, billing_mode__in=ENERGY_BILLING_MODES)
            .exclude(pk=self.pk), self.valid_from, self.valid_to or date.max,
        ).order_by("valid_from", "name", "pk")
        fixed = self.billing_mode == BillingMode.FIXED_SHARE
        if self.is_local_energy_base():
            local = others.filter(category=TariffCategory.ENERGY, energy_type=EnergyType.LOCAL)
            conflict = (local if fixed else local.filter(billing_mode=BillingMode.FIXED_SHARE)).first()
            if conflict:
                raise ValidationError({"valid_from": model_error(
                    f'End the overlapping local energy tariff "{conflict.name}" before using fixed share.',
                    "fixed_share_local_overlap", name=conflict.name, date=max(self.valid_from, conflict.valid_from).isoformat(),
                )})
            if not fixed:
                return
        windows = [self] if fixed else list(others.filter(billing_mode=BillingMode.FIXED_SHARE))
        if not windows:
            return
        bases = [t for t in others.filter(energy_type=EnergyType.FEED_IN) if t.is_feed_in_base()]
        # Ordered by start inside one window: if any two overlap, an adjacent pair does too.
        pairs = pairwise(bases) if fixed else ((self, other) for other in bases)
        for first, second in pairs:
            for window in windows:
                start = max(first.valid_from, second.valid_from, window.valid_from)
                if start <= min(t.valid_to or date.max for t in (first, second, window)):
                    raise ValidationError({"valid_from": model_error(
                        f'Fixed share needs one feed-in base. "{first.name}" and "{second.name}" overlap. '
                        'Change their dates or mark eligible supplements as add-ons.',
                        "fixed_share_feed_in_overlap", name=first.name, other=second.name, date=start.isoformat(),
                    )})

    def _dynamic_source_errors(self) -> dict[str, ValidationError]:
        """Check that a fetched series can actually price this tariff.

        The series carries a price per kWh and nothing else, and it carries one
        specific component of the operator's tariff. So the tariff has to be
        billed per kWh, and what it says it *is* has to match what the endpoint
        serves — a source of feed-in remuneration cannot price grid consumption
        no matter how the tariff is labelled.
        """
        if self.dynamic_source_id is None:
            return {}
        if self.billing_mode != BillingMode.ENERGY:
            return {
                "dynamic_source": (
                    model_error(
                        "A price series bills per kWh, so it can only be used by a tariff billed "
                        f"by energy — not by {self.get_billing_mode_display().lower()}.",
                        "source_energy_only",
                    )
                )
            }
        try:
            source = self.dynamic_source
        except DynamicTariffSource.DoesNotExist:
            return {"dynamic_source": model_error("This price series no longer exists.", "source_missing")}
        if source.api_version == DynamicApiVersion.BFE_MARKET_PRICE and source.tariff_type != EnergyType.FEED_IN:
            return {"dynamic_source": model_error(
                "Select the BFE day-ahead market-price source.", "premium_market_source",
            )}
        if source.api_version == DynamicApiVersion.V2_0_0 and not source.tariff_name.strip():
            return {"dynamic_source": model_error(V2_PRODUCT_REQUIRED, "product_required")}
        expected = ENERGY_TYPE_BY_DYNAMIC_TARIFF_TYPE.get(source.tariff_type)
        if expected is None:
            return {
                "dynamic_source": model_error(
                    "Storage refunds require storage-qualified metering and cannot be billed as exported energy.",
                    "storage_refund",
                )
            }
        if expected is not None and self.energy_type != expected:
            return {
                "energy_type": (
                    model_error(
                        f"This price series serves {source.get_tariff_type_display().lower()}, "
                        f"which prices {EnergyType(expected).label.lower()} energy, not "
                        f"{EnergyType(self.energy_type).label.lower() if self.energy_type else 'nothing'}.",
                        "source_type_mismatch",
                    )
                )
            }
        return {}

    def _feed_in_premium_errors(self) -> dict[str, ValidationError]:
        if self.feed_in_pricing_mode != FeedInPricingMode.STATUTORY_PREMIUM:
            return {"rmp_source": model_error(
                "A reference price source requires statutory premium pricing.", "rmp_source_mode",
            )} if self.rmp_source_id else {}

        errors = {}
        if not self.feed_in_settlement_confirmed:
            errors["feed_in_settlement_confirmed"] = model_error(
                "Confirm the agreed community settlement and common eligibility for all installations.",
                "premium_settlement_required",
            )
        if self.billing_mode != BillingMode.ENERGY or self.energy_type != EnergyType.FEED_IN:
            errors["feed_in_pricing_mode"] = model_error(
                "The statutory premium only applies to feed-in energy.", "premium_feed_in_only",
            )
        minimum = self.minimum_price_chf_per_kwh
        if not isinstance(minimum, Decimal) or not minimum.is_finite() or minimum <= 0:
            errors["minimum_price_chf_per_kwh"] = model_error(
                "Enter a positive statutory minimum price.", "premium_minimum_required",
            )
        try:
            market_source, rmp_source = self.dynamic_source, self.rmp_source
        except DynamicTariffSource.DoesNotExist:
            # The ForeignKey field validator already reports the missing source.
            return errors
        if market_source is None or market_source.api_version != DynamicApiVersion.BFE_MARKET_PRICE:
            errors["dynamic_source"] = model_error(
                "Select the BFE day-ahead market-price source.", "premium_market_source",
            )
        # Keep the picker predicate isQuarterlyReferenceSource in sync.
        if rmp_source is None or not (
            rmp_source.api_version == DynamicApiVersion.BFE_RMP
            and rmp_source.tariff_type == EnergyType.FEED_IN
            and is_quarterly_publication(rmp_source.url)
            and rmp_source.tariff_name in PREMIUM_TECHNOLOGIES
        ):
            errors["rmp_source"] = model_error(
                "Select the quarterly BFE reference price for PV or hydropower.", "premium_quarterly_source",
            )
        return errors

    def _is_feed_in_energy(self) -> bool:
        return self.billing_mode == BillingMode.ENERGY and self.energy_type == EnergyType.FEED_IN

    def is_feed_in_base(self) -> bool:
        return (
            self.billing_mode in {BillingMode.ENERGY, BillingMode.PERCENTAGE_OF_ENERGY}
            and self.energy_type == EnergyType.FEED_IN
            and self.feed_in_role == FeedInRole.BASE
        )

    def is_feed_in_reference_for(self, local: "Tariff") -> bool:
        """Eligible feed-in payment for this local tariff version, before date filtering."""
        return self.is_feed_in_base() or (
            local.include_feed_in_add_ons and self._is_feed_in_energy() and self.feed_in_role == FeedInRole.ADD_ON
        )

    def _feed_in_role_errors(self) -> dict[str, ValidationError]:
        if self.feed_in_role != FeedInRole.ADD_ON:
            return {}
        if not self._is_feed_in_energy():
            return {"feed_in_role": model_error(
                "Only a feed-in tariff billed by energy can be an add-on.", "add_on_feed_in_only",
            )}
        if self.feed_in_pricing_mode == FeedInPricingMode.STATUTORY_PREMIUM:
            return {"feed_in_role": model_error(
                "A statutory premium tariff pays the base remuneration, so it cannot be an add-on.",
                "premium_add_on",
            )}
        return {}

    def _base_feed_in_overlap_errors(self) -> dict[str, ValidationError]:
        """Refuse a second base feed-in tariff wherever a statutory premium tariff applies (spec §6.1)."""
        if not (self.zev_id and self.valid_from and self.is_feed_in_base()):
            return {}
        premium = self.feed_in_pricing_mode == FeedInPricingMode.STATUTORY_PREMIUM
        overlapping = active_during(
            Tariff.objects.exclude(pk=self.pk).filter(zev_id=self.zev_id),
            self.valid_from, self.valid_to or date.max,
        )
        conflict = (
            overlapping.filter(
                energy_type=EnergyType.FEED_IN,
                feed_in_role=FeedInRole.BASE,
                billing_mode__in=[BillingMode.ENERGY, BillingMode.PERCENTAGE_OF_ENERGY],
            ) if premium
            else overlapping.filter(feed_in_pricing_mode=FeedInPricingMode.STATUTORY_PREMIUM)
        ).order_by("valid_from", "name").first()
        if conflict is None:
            return {}
        overlap_from = max(self.valid_from, conflict.valid_from).isoformat()
        message = f'Base feed-in tariff "{conflict.name}" overlaps from {overlap_from}. Change the validity dates.'
        other_base = conflict if premium else self
        if other_base._is_feed_in_energy() and other_base.feed_in_pricing_mode != FeedInPricingMode.STATUTORY_PREMIUM:
            name = f'"{conflict.name}"' if premium else "this tariff"
            message += f" Or mark {name} as an add-on if it is a supplement such as HKN."
        return {"valid_from": model_error(
            message, "premium_base_overlap", name=conflict.name, date=overlap_from,
        )}

    def save(self, *args, **kwargs):
        with transaction.atomic():
            lock_tariff_writes(self.zev_id)
            self.full_clean()
            super().save(*args, **kwargs)

    def __str__(self):
        descriptor = self.get_energy_type_display() if self.energy_type else self.get_billing_mode_display()
        return f"{self.name} ({descriptor}) from {self.valid_from}"


class TariffPeriod(models.Model):
    """A price band within a tariff.

    A flat band covers its months in full. Other bands can also be
    restricted to certain weekdays and hours.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tariff = models.ForeignKey(Tariff, on_delete=models.CASCADE, related_name="periods")
    period_type = models.CharField(max_length=10, choices=PeriodType.choices, default=PeriodType.FLAT)
    # What to call a BAND on an invoice or a contract, where "band" alone says
    # nothing. Blank falls back to the band's time window, which is always
    # known; HT/NT and flat have names already and leave this empty.
    label = models.CharField(
        max_length=60, blank=True,
        help_text="Name for this band, e.g. 'Peak'. Only used for period type 'band'.",
    )
    price_chf_per_kwh = models.DecimalField(
        max_digits=8, decimal_places=5, null=True, blank=True,
        help_text="Price in CHF per kWh. Required on a band of an energy tariff, "
                  "and must be null on a percentage-of-energy tariff.",
    )
    percentage = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0)],
        help_text="Percentage of all grid energy tariffs used as the effective price. "
                  "Only for percentage-of-energy tariffs.",
    )
    time_from = models.TimeField(null=True, blank=True, help_text="Start of this period (HH:MM)")
    time_to = models.TimeField(null=True, blank=True, help_text="End of this period (HH:MM)")
    weekdays = models.CharField(
        max_length=20, blank=True,
        validators=[validate_weekday_list],
        help_text="Comma-separated weekday numbers 0-6 (Mon-Sun). Leave blank for all days.",
    )
    # Swiss grid operators commonly price winter and summer differently, and
    # the VSE/AES tariff standard publishes that as a months array per band.
    months = models.CharField(
        max_length=40, blank=True,
        validators=[validate_month_list],
        help_text="Comma-separated month numbers 1-12. Leave blank for all months.",
    )

    class Meta:
        # Ordered by start time within a period type, so a tariff with several
        # bands reads down the day. `time_from` is usually null for flat bands, and
        # SQLite and Postgres disagree on where nulls sort, so the expression
        # says which end explicitly rather than inheriting the backend's
        # opinion — the engine's fallback reads periods[0] and must not depend
        # on that. `id` keeps the total order for bands that start together.
        ordering = ["period_type", models.F("time_from").asc(nulls_first=True), "id"]
        constraints = [
            models.CheckConstraint(
                name="tariffperiod_exactly_one_price",
                condition=(
                    Q(price_chf_per_kwh__isnull=False, percentage__isnull=True)
                    | Q(price_chf_per_kwh__isnull=True, percentage__isnull=False)
                ),
            ),
        ]

    def clean(self):
        self.validate_band_fields()
        # Admin inlines defer the sibling rule until the formset has all edits.
        if (
            not getattr(self, "_defer_flat_timed_validation", False)
            and self.tariff_id
            and not self.tariff._state.adding
        ):
            self.validate_flat_timed_conflict(self.tariff.periods.exclude(pk=self.pk))

    def validate_band_fields(self):
        # Enforce this at model level because admin writes bypass the serializer.
        if self.tariff_id and self.tariff.dynamic_source_id:
            raise ValidationError(
                {
                    "tariff": model_error(
                        "A tariff priced from a fetched series cannot carry price bands.",
                        "dynamic_bands",
                    )
                }
            )
        # A band that prices no month at all is simply unreachable.
        if self.months and not self.months.replace(",", "").strip():
            raise ValidationError(
                {
                    "months": model_error(
                        "Leave months blank to apply in every month.", "months_blank"
                    )
                }
            )

        if self.tariff_id:
            billing_mode = self.tariff.billing_mode
            if billing_mode == BillingMode.DEMAND:
                raise ValidationError({"tariff": model_error("Demand has no bands.", "bands_energy_only")})
            if billing_mode == BillingMode.FIXED_SHARE:
                raise ValidationError({"tariff": model_error("Fixed share has no bands.", "bands_energy_only")})
            if billing_mode == BillingMode.ENERGY:
                errors = {}
                if self.price_chf_per_kwh is None:
                    errors["price_chf_per_kwh"] = model_error("A price band needs a price.", "price_required")
                if self.percentage is not None:
                    errors["percentage"] = model_error(
                        "Only percentage-of-energy tariffs take a percentage.",
                        "percentage_mode_only",
                    )
                if errors:
                    raise ValidationError(errors)
            elif billing_mode == BillingMode.PERCENTAGE_OF_ENERGY:
                errors = {}
                if self.percentage is None:
                    errors["percentage"] = model_error(
                        "A percentage band needs a percentage.", "percentage_required"
                    )
                if self.price_chf_per_kwh is not None:
                    errors["price_chf_per_kwh"] = model_error(
                        "A percentage band takes a percentage, not a price.",
                        "percentage_not_price",
                    )
                if errors:
                    raise ValidationError(errors)

    def flat_schedule_key(self):
        """Compare the season separately from legacy hours and weekdays."""
        def mask(raw, all_values):
            try:
                return parse_number_list(raw) or all_values
            except ValueError:
                # A malformed historical mask should not block an unrelated replacement.
                return raw

        return mask(self.months, ALL_MONTHS), (self.time_from, self.time_to, mask(self.weekdays, ALL_WEEKDAYS))

    def validate_flat_schedule(self):
        """Reject new flat restrictions at editor boundaries, leaving stored rows and archives intact."""
        if self.period_type != PeriodType.FLAT:
            return
        # A PATCH can inherit a weekday mask from before field validation.
        try:
            validate_weekday_list(self.weekdays)
        except ValidationError as exc:
            raise ValidationError({"weekdays": exc}) from exc
        days = parse_number_list(self.weekdays)
        if self.time_from != self.time_to or (days and days != ALL_WEEKDAYS):
            raise ValidationError({
                "period_type": model_error(
                    "A flat price band applies all day, every day of the selected months. "
                    "Choose another band type to set hours or weekdays.",
                    "flat_band_schedule",
                ),
            })

    def validate_flat_timed_conflict(self, siblings):
        """Reject overlap between flat and timed bands against saved or unsaved siblings."""
        try:
            validate_month_list(self.months)
        except ValidationError:
            # Field validation reports the malformed mask.
            return
        # Parse current masks without the resolver's cache.
        months = parse_number_list(self.months) or ALL_MONTHS
        is_flat = self.period_type == PeriodType.FLAT
        for sibling in siblings:
            if (sibling.period_type == PeriodType.FLAT) == is_flat:
                continue
            try:
                sibling_months = parse_number_list(sibling.months) or ALL_MONTHS
            except ValueError:
                continue
            shared = months & sibling_months
            if shared:
                raise ValidationError(
                    {
                        "period_type": model_error(
                            "A flat band and a timed band cannot both apply in months "
                            f"{format_number_list(shared)}: the flat price is used for every hour, "
                            "so the timed bands would never apply. Give them different months, "
                            "or make them all timed.",
                            "flat_timed_conflict",
                            months=sorted(shared),
                        )
                    }
                )

    @property
    def display_name(self) -> str:
        """What to call this band where a name is needed.

        A BAND has no conventional name, so it falls back to its window — which
        is what actually distinguishes it from its siblings.
        """
        if self.period_type != PeriodType.BAND:
            return self.get_period_type_display()
        if self.label:
            return self.label
        if self.time_from and self.time_to:
            return f"{hhmm(self.time_from)}\u2013{hhmm(self.time_to)}"
        return self.get_period_type_display()

    def __str__(self):
        if self.percentage is not None:
            return f"{self.tariff.name} / {self.get_period_type_display()} @ {self.percentage}%"
        return f"{self.tariff.name} / {self.get_period_type_display()} @ {self.price_chf_per_kwh} CHF/kWh"
