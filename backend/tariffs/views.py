from collections import defaultdict, deque
from functools import partial
from datetime import timedelta
import logging
from uuid import uuid4

from django.core.exceptions import ValidationError as DjangoValidationError
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError as DRFValidationError
from rest_framework.response import Response
from rest_framework.parsers import JSONParser
from rest_framework.permissions import IsAuthenticated
from django.db import transaction
from django.db.models import Avg, Count, IntegerField, Max, Min, OuterRef, Q, Subquery, Value
from django.db.models.deletion import ProtectedError
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.dateparse import parse_date
from accounts.permissions import HasZevAccess
from config.pagination import ContractPageNumberPagination
from zev import access
from allocation.validity import period_window
from .demand import DemandRequestSerializer, DemandResultSerializer, month_end, statement, validate_month
from .display_pricing import build_tariff_display_summaries
from .dynamic.fetch import coverage_gaps
from .dynamic.storage import PriceSeriesConflict
from .dynamic.evidence import lock_sources
from .dynamic.components import aggregated_tariff_types
from .dynamic.discovery import discover_endpoint
from .dynamic.locking import dynamic_source_lock
from .dynamic.adapters import DynamicApiVersion
from .dynamic.models import DynamicPricePoint, DynamicTariffSource
from .dynamic.services import (
    clear_source_points,
    create_or_reuse_source,
    recheck_source_capabilities,
    tariff_has_dynamic_billing_evidence,
)
from .importers.remote import TariffFetchError
from .dynamic.vse_v1 import DynamicTariffResponseError
from .models import BillingMode, FeedInPricingMode, PeriodType, Tariff, TariffPeriod, lock_tariff_writes
from zev.scoping import ZevScopedQuerySetMixin
from .serializers import (
    DynamicPriceHistoryQuerySerializer,
    DynamicSourceConfirmationSerializer,
    DynamicSourceFetchSerializer,
    DynamicSourceDiscoverySerializer,
    DynamicTariffSourceSerializer,
    DynamicTariffSourceWriteSerializer,
    TariffPeriodSerializer,
    TariffProgressionQuerySerializer,
    TariffSerializer,
    TariffSeriesSerializer,
    TariffUpdateSerializer,
    apply_tariff_changes,
)
from .series import active_version, find_gaps, plan_new_version, series_key, sort_versions
from .tasks import fetch_dynamic_prices
from .errors import TariffErrorResponseMixin, annotate_validation_error, error_detail, exception_detail, model_validation_error
from audit.models import AuditActionCategory, AuditEventStatus
from audit.mixins import AuditedUpdateMixin
from audit.services import record_audit_event


# Every audit event in this module is a tariff event; bind the category once.
_record_tariff_event = partial(record_audit_event, action_category=AuditActionCategory.TARIFF)
logger = logging.getLogger(__name__)
ZEV_FILTER = OpenApiParameter("zev_id", OpenApiTypes.UUID, description="Filter results to one ZEV.")


def _source_busy_response():
    return Response(
        {
            "detail": error_detail(
                "This source is currently being fetched. Try again shortly.",
                "source_busy",
            )
        },
        status=status.HTTP_409_CONFLICT,
    )


def _record_period_created(request, period):
    _record_tariff_event(
        request=request,
        action_type="tariff_period.create",
        target_type="tariffs.TariffPeriod",
        target=period,
        target_id=str(period.pk),
        target_display=period.period_type,
        summary=f"Created tariff period {period.period_type} for tariff {period.tariff.name}.",
        metadata={"tariff_id": str(period.tariff_id)},
    )


DEFAULT_MAX_PRICE_HISTORY_DAYS = 31
# A BFE reference-price point covers a whole quarter or month, not a
# quarter-hour — the entire published history is a few dozen rows, so a wide
# range costs nothing to query. The cap still exists so a client can't be
# pointed at an unbounded range by construction.
MAX_PRICE_HISTORY_DAYS_BY_API_VERSION = {
    DynamicApiVersion.BFE_RMP: 20 * 366,
}


def _parse_required_date(raw, field: str):
    """Parse an ISO date, raising a DRF error the client can act on."""
    try:
        parsed = parse_date(str(raw)) if raw else None
    except ValueError:
        parsed = None
    if parsed is None:
        raise DRFValidationError(
            {
                field: [
                    error_detail("Enter a valid ISO date (YYYY-MM-DD).", "invalid_date")
                ]
            }
        )
    return parsed


def _save_or_400(tariff) -> None:
    """Save a tariff, turning model validation failures into a 400 with field errors."""
    try:
        tariff.save()
    except DjangoValidationError as exc:
        raise model_validation_error(exc, serializer=TariffSerializer(instance=tariff)) from exc


def _apply_price_overrides(tariff, data: dict) -> None:
    """Apply explicit prices to a copy. Omitted fields keep their source values."""
    if tariff.billing_mode == BillingMode.DEMAND and (
        data.get("periods") or {"initial_percentage", "initial_periods", "demand_months", "published_power"} & data.keys()
    ):
        raise DRFValidationError({"billing_mode": error_detail("Demand has no bands or copied bills.", "demand_mode")})
    if tariff.billing_mode == BillingMode.FIXED_SHARE and (
        data.get("periods") or "initial_percentage" in data or "initial_periods" in data
    ):
        raise DRFValidationError({"periods": error_detail("Fixed share has no bands.", "bands_energy_only")})
    changes = {key: data[key] for key in ('fixed_price_chf', 'minimum_price_chf_per_kwh') if key in data}
    fields = TariffSerializer().fields
    overrides = [
        'feed_in_pricing_mode', 'rmp_source', 'feed_in_role', 'feed_in_settlement_confirmed', 'dynamic_source',
        'producer_share_percent', 'include_feed_in_add_ons', 'local_zero_floor',
        'grid_price_cap_percent', 'price_chf_per_kw',
    ]
    for field in overrides:
        if field in data:
            try:
                changes[field] = fields[field].run_validation(data[field])
            except DRFValidationError as exc:
                raise DRFValidationError({field: exc.detail}) from exc
    mode = changes.get('feed_in_pricing_mode', tariff.feed_in_pricing_mode)
    if mode == FeedInPricingMode.FLOOR and 'dynamic_source' in changes:
        if getattr(changes['dynamic_source'], 'pk', None) != tariff.dynamic_source_id:
            raise DRFValidationError({'dynamic_source': [error_detail(
                "A floor copy keeps the original price source.", "floor_source_inherited",
            )]})
    apply_tariff_changes(tariff, changes)


def _copied_pricing(source) -> dict:
    """The version-specific pricing and role a new version or duplicate inherits from ``source``."""
    return {
        "feed_in_pricing_mode": source.feed_in_pricing_mode,
        "rmp_source_id": source.rmp_source_id,
        "minimum_price_chf_per_kwh": source.minimum_price_chf_per_kwh,
        "feed_in_role": source.feed_in_role,
        "price_chf_per_kw": source.price_chf_per_kw,
        "producer_share_percent": source.producer_share_percent,
        "include_feed_in_add_ons": source.include_feed_in_add_ons,
        "local_zero_floor": source.local_zero_floor,
        "grid_price_cap_percent": source.grid_price_cap_percent,
    }


def _copy_or_replace_periods(source, target, periods_data) -> None:
    """Give ``target`` the price bands of ``source``, or the supplied ones.

    Prices live on ``TariffPeriod``, not on the tariff, so a copy that skipped
    the bands would produce a version priced at nothing.
    """
    if target.dynamic_source_id:
        if periods_data:
            raise DRFValidationError(
                error_detail(
                    "A tariff priced from a fetched series cannot carry price bands.",
                    "dynamic_bands",
                )
            )
        return

    if periods_data is None:
        TariffPeriod.objects.bulk_create([
            TariffPeriod(
                tariff=target,
                period_type=period.period_type,
                label=period.label,
                price_chf_per_kwh=period.price_chf_per_kwh,
                percentage=period.percentage,
                time_from=period.time_from,
                time_to=period.time_to,
                weekdays=period.weekdays,
                months=period.months,
            )
            for period in source.periods.all()
        ])
        return

    # DRF trims masks. Restore each occurrence once, in source order for repeated schedules.
    copied_flat_schedules = defaultdict(deque)
    for period in source.periods.all():
        if period.period_type == PeriodType.FLAT:
            copied_flat_schedules[period.flat_schedule_key()].append((period.months, period.weekdays))
    for index, period_data in enumerate(periods_data):
        payload = dict(period_data)
        payload.pop('id', None)
        payload['tariff'] = str(target.pk)
        serializer = TariffPeriodSerializer(data=payload, context={"copied_flat_schedules": copied_flat_schedules})
        try:
            serializer.is_valid(raise_exception=True)
        except DRFValidationError as exc:
            raise DRFValidationError({"periods": [{} for _ in range(index)] + [exc.detail]}) from exc
        serializer.save()


class _TariffWriteViewSet(TariffErrorResponseMixin, AuditedUpdateMixin, ZevScopedQuerySetMixin, viewsets.ModelViewSet):
    pagination_class = ContractPageNumberPagination
    permission_classes = [IsAuthenticated, HasZevAccess]

    def _lock_for_write(self, instance=None, *, data=None):
        """Authorize the destination before locking, then validate against committed data."""
        current_id = self._zev_of(instance).pk if instance is not None else None
        communities = {current_id} if current_id else set()
        field = self.scope_parent_path[0]
        target = None
        if isinstance(data, dict) and field in data:
            serializer = self.get_serializer()
            try:
                target = serializer.fields[field].run_validation(data[field])
            except DRFValidationError as exc:
                detail = {field: exc.detail}
                annotate_validation_error(detail, serializer)
                raise DRFValidationError(detail) from exc
            self.assert_within_scope({field: target})
            communities.add(self.resolve_scope_zev({field: target}).pk)

        # Moves lock both communities in UUID order (ADR 0038).
        for key in sorted(communities):
            lock_tariff_writes(key)
        access.refresh_write_access(self.request.user)
        # A band destination may have moved to another community during the wait.
        if isinstance(target, Tariff) and not Tariff.objects.filter(pk=target.pk, zev_id=target.zev_id).exists():
            raise NotFound()
        if instance is None:
            return None
        current = self.get_object()
        if self._zev_of(current).pk != current_id:
            raise NotFound()
        self.assert_target_not_disabled(current)
        return current

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        # Preserve concurrent changes to fields omitted from PATCH.
        current = self._lock_for_write(self.get_object(), data=request.data)
        serializer = self.get_serializer(current, data=request.data, partial=kwargs.get("partial", False))
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return Response(serializer.data)


@extend_schema(parameters=[ZEV_FILTER], methods=["GET", "PUT", "PATCH", "DELETE"])
@extend_schema_view(
    update=extend_schema(request=TariffUpdateSerializer),
    partial_update=extend_schema(request=TariffUpdateSerializer),
)
class TariffViewSet(_TariffWriteViewSet):
    """Tariff versions with the same name in one ZEV form a series."""


    tariff_error_statuses = {"progression": (404, 422)}
    queryset = Tariff.objects.none()  # Model for OpenAPI. get_queryset scopes each request.
    serializer_class = TariffSerializer
    zev_lookup = "zev"
    participant_path = None
    scope_parent_path = ("zev",)

    audit_action_category = AuditActionCategory.TARIFF
    audit_action_type = "tariff.update"
    audit_target_type = "tariffs.Tariff"
    audit_target_label = "tariff"

    def get_audit_target_display(self, instance):
        return instance.name

    def get_queryset(self):
        return self.scope_queryset(Tariff.objects.all())

    def _display_context(self, tariffs, *, as_of, partial=False):
        return {
            **self.get_serializer_context(),
            "display_summaries": build_tariff_display_summaries(tariffs, as_of=as_of, partial=partial),
        }

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset()).select_related("dynamic_source", "rmp_source").prefetch_related("periods")
        page = self.paginate_queryset(queryset)
        tariffs = list(page if page is not None else queryset)
        context = self._display_context(tariffs, as_of=timezone.localdate(), partial=page is not None)
        data = self.get_serializer(tariffs, many=True, context=context).data
        return self.get_paginated_response(data) if page is not None else Response(data)

    def perform_create(self, serializer):
        tariff = super().perform_create(serializer)
        _record_tariff_event(
            request=self.request,
            action_type="tariff.create",
            target_type="tariffs.Tariff",
            target=tariff,
            target_id=str(tariff.pk),
            target_display=tariff.name,
            summary=f"Created tariff {tariff.name}.",
            metadata={"zev_id": str(tariff.zev_id), "category": tariff.category},
        )
        # Bands sent with the tariff read in the audit log like bands added
        # one by one. A percentage tariff's initial band stays unlogged.
        if serializer.validated_data.get("initial_periods"):
            for period in tariff.periods.all():
                _record_period_created(self.request, period)

    @transaction.atomic
    def perform_destroy(self, instance):
        instance = self._lock_for_write(instance)
        if instance.demand_months:
            raise DRFValidationError({"detail": error_detail(
                "Clear the monthly confirmations first.", "demand_locked",
            )})
        # Preserve the billed-tariff workflow guard; frozen provenance is
        # retained independently of the tariff row.
        if any(
            tariff_has_dynamic_billing_evidence(
                zev_id=instance.zev_id, valid_from=instance.valid_from,
                valid_to=instance.valid_to, dynamic_source_id=source_id,
            )
            for source_id in (instance.dynamic_source_id, instance.rmp_source_id)
            if source_id is not None
        ):
            raise DRFValidationError({
                "detail": (
                    error_detail("This tariff priced a non-cancelled invoice from its dynamic source. "
                    "End its validity instead of deleting it.", "billed_delete")
                )
            })
        tariff_id = str(instance.pk)
        name = instance.name
        zev_id = str(instance.zev_id)
        instance.delete()
        _record_tariff_event(
            request=self.request,
            action_type="tariff.delete",
            target_type="tariffs.Tariff",
            target_id=tariff_id,
            target_display=name,
            summary=f"Deleted tariff {name}.",
            metadata={"zev_id": zev_id},
        )

    @extend_schema(request=DemandRequestSerializer, responses={200: DemandResultSerializer, 204: None})
    @action(detail=True, methods=["post"], parser_classes=[JSONParser])
    @transaction.atomic
    def demand(self, request, pk=None):
        """Review or settle a single operator statement. Never accept a client allocation."""
        from invoices.demand import DemandError, DemandLedger, distribution, existing_items
        from zev.locks import lock_billing_inputs, lock_zev_key_share

        instance = self.get_object()
        if not access.can_manage(request.user, instance.zev):
            raise PermissionDenied()
        lock_zev_key_share(instance.zev_id)
        lock_billing_inputs(instance.zev_id)
        tariff = self._lock_for_write(instance)
        if not access.can_manage(request.user, tariff.zev):
            raise PermissionDenied()
        serializer = DemandRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        month = data["month"]
        key = month.isoformat()
        operation = data["operation"]
        saved = tariff.demand_months.get(key)
        try:
            validate_month(tariff, month)
            if operation == "clear":
                if not saved or data["digest"] != saved.get("digest") or existing_items(tariff.zev, month).exists():
                    raise ValueError("demand_conflict")
                del tariff.demand_months[key]
            else:
                if operation == "inspect" and not saved:
                    return Response(status=204)
                terms = saved["terms"] if operation == "inspect" else statement(tariff, data)
                try:
                    result = distribution(tariff, terms, tariff.zev, month_end(month))
                except DemandError:
                    if operation != "inspect":
                        raise
                    result = None
                if operation == "inspect" and (result is None or result["digest"] != saved["digest"]):
                    # Keep a stale confirmation removable even if the operator
                    # connection changed or the allocation data has disappeared.
                    return Response(DemandResultSerializer({
                        **terms, **saved["summary"], "shares": [], "digest": saved["digest"], "confirmed": False,
                    }).data)
                conflicts = DemandLedger(tariff.zev, month, month_end(month)).conflicts(result)
                digest = result["digest"]
                result["conflicts"] = conflicts
                if saved:
                    result["previous_digest"] = saved["digest"]
                if operation != "confirm":
                    result["confirmed"] = bool(saved and saved["digest"] == digest)
                    return Response(DemandResultSerializer(result).data)
                previous = saved["digest"] if saved else None
                if digest != data["digest"] or data.get("previous_digest") != previous:
                    raise ValueError("demand_changed")
                if any(invoice.status != "draft" for invoice in conflicts):
                    raise ValueError("demand_conflict")
                tariff.demand_months[key] = {
                    "terms": terms, "digest": digest, "share_count": len(result["shares"]),
                    "summary": {k: result[k] for k in ("total_chf", "grid_kwh", "vat_mode", "vat_rate")},
                }
                result["confirmed"] = True
        except ValueError as exc:
            details = exc.details() if isinstance(exc, DemandError) else {}
            raise DRFValidationError({"detail": error_detail(
                "Review the connection demand details.", str(exc), **details,
            )}) from exc
        tariff.save(update_fields=["demand_months", "updated_at"])
        _record_tariff_event(
            request=request, action_type=f"tariff.demand_{operation}", target_type="tariffs.Tariff",
            target=tariff, target_id=str(tariff.pk), target_display=tariff.name,
            summary=f"Demand {operation} for {key}.", metadata={"zev_id": str(tariff.zev_id), "month": key},
        )
        return Response(status=204) if operation == "clear" else Response(DemandResultSerializer(result).data)

    # ── Versioning ───────────────────────────────────────────────────────────
    #
    # Tariffs sharing a name within a ZEV are versions of one another; the model
    # already guarantees their windows do not overlap, and the engine already
    # resolves the right one per day. These endpoints add the missing
    # affordances: grouping them for display, and editing the timeline without
    # hand-computing end dates.

    @extend_schema(responses={200: OpenApiResponse(
        TariffSeriesSerializer(many=True), description="Unpaginated. Each version includes its bands.",
    )})
    @action(detail=False, methods=['get'], url_path='series', pagination_class=None)
    def list_series(self, request):
        """Tariffs grouped into series, newest version first, with gaps flagged."""
        today = timezone.localdate()
        # ``?zev_id=`` is applied by ``scope_queryset`` for every ZEV-scoped
        # viewset, so this action no longer filters it a second time.
        tariffs = list(self.get_queryset().select_related('dynamic_source', 'rmp_source').prefetch_related('periods'))

        grouped: dict[tuple, list] = {}
        for tariff in tariffs:
            grouped.setdefault(series_key(tariff), []).append(tariff)

        # Batch price reads across version-specific reference dates.
        context = self._display_context(tariffs, as_of=today)

        payload = []
        for versions in grouped.values():
            ordered = sort_versions(versions)
            newest = ordered[-1]
            active = active_version(ordered, today)
            payload.append({
                'zev': str(newest.zev_id),
                'name': newest.name,
                # Identity fields are invariant across a series (enforced in
                # Tariff.clean), so reading them off any version is safe.
                'category': newest.category,
                'billing_mode': newest.billing_mode,
                'energy_type': newest.energy_type,
                'version_count': len(ordered),
                'active_version_id': str(active.pk) if active else None,
                'gaps': [
                    {'start': gap.start.isoformat(), 'end': gap.end.isoformat()}
                    for gap in find_gaps(ordered)
                ],
                'versions': self.get_serializer(
                    list(reversed(ordered)), many=True, context=context,
                ).data,
            })

        payload.sort(key=lambda series: (series['category'], series['name'].lower()))
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='progression')
    def progression(self, request):
        """The combined per-kWh price of one energy type over time (read-only).

        The optional inclusive ``from`` and ``to`` dates may span the full
        calendar. A dynamic price needed on 0001-01-01 or 9999-12-31
        returns 400 with ``invalid_date`` on the affected boundary.

        See ``docs/specs/2026-11-tariff-progression.md``. The ZEV is resolved
        through the caller's view access, so one they cannot see is a 404 rather
        than an empty answer.
        """
        from invoices.tariff_progression import TooManyBands, UnsupportedDate, build_progression
        from zev.models import Zev

        params = request.query_params
        query = TariffProgressionQuerySerializer(data={
            'zev_id': params.get('zev_id'),
            'energy_type': params.get('energy_type'),
            **({'date_from': params['from']} if params.get('from') else {}),
            **({'date_to': params['to']} if params.get('to') else {}),
        })
        if not query.is_valid():
            errors = {{'date_from': 'from', 'date_to': 'to'}.get(key, key): value
                      for key, value in query.errors.items()}
            return Response(errors, status=status.HTTP_400_BAD_REQUEST)
        data = query.validated_data

        zev = Zev.objects.filter(pk=data['zev_id']).first()
        if zev is None or not access.can_view(request.user, zev):
            raise NotFound()

        tariffs = self.get_queryset().filter(zev=zev).select_related('dynamic_source', 'rmp_source').prefetch_related('periods')
        try:
            payload = build_progression(
                zev, tariffs, data['energy_type'],
                date_from=data.get('date_from'), date_to=data.get('date_to'),
                today=timezone.localdate(),
            )
        except UnsupportedDate as error:
            return Response(
                {str(error): [error_detail(
                    "Dynamic prices require dates between 0001-01-02 and 9999-12-30.", "invalid_date",
                )]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except TooManyBands as error:
            return Response(
                {
                    'detail': error_detail(
                        f'Too many distinct bands to chart ({error}). Choose a narrower date range.',
                        'too_many_bands',
                    ),
                    'code': 'too_many_bands',
                },
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        return Response(payload)

    @action(detail=True, methods=['post'], url_path='new-version')
    @transaction.atomic
    def new_version(self, request, pk=None):
        """Start a new version of this tariff, closing the previous one.

        Copies the source version's configuration and price bands, then lets the
        payload override the prices.
        """
        source = self._lock_for_write(self.get_object())
        valid_from = _parse_required_date(request.data.get('valid_from'), 'valid_from')

        siblings = Tariff.objects.filter(zev_id=source.zev_id, name=source.name)
        if any(version.valid_from == valid_from for version in siblings):
            return Response(
                {
                    "valid_from": [
                        error_detail(
                            f'A version of "{source.name}" already starts on {valid_from.isoformat()}.',
                            "duplicate_date",
                            name=source.name,
                            date=valid_from.isoformat(),
                        )
                    ]
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        window = plan_new_version(siblings, valid_from)

        # The plan only shortens the predecessor. Skip its full_clean() so a
        # missing settlement confirmation cannot block a valid new version.
        if window.predecessor_valid_to is not None and source.billing_mode == BillingMode.DEMAND:
            previous = siblings.get(pk=window.predecessor_id)
            previous.valid_to = window.predecessor_valid_to
            _save_or_400(previous)
        elif window.predecessor_valid_to is not None:
            siblings.filter(pk=window.predecessor_id).update(
                valid_to=window.predecessor_valid_to, updated_at=timezone.now(),
            )

        new_version = Tariff(
            zev_id=source.zev_id,
            name=source.name,
            category=source.category,
            billing_mode=source.billing_mode,
            energy_type=source.energy_type,
            split_key=source.split_key,
            fixed_price_chf=source.fixed_price_chf,
            notes=source.notes,
            valid_from=valid_from,
            valid_to=window.valid_to,
            dynamic_source=source.dynamic_source,
            **_copied_pricing(source),
        )
        _apply_price_overrides(new_version, request.data)
        _save_or_400(new_version)
        _copy_or_replace_periods(source, new_version, request.data.get('periods'))

        _record_tariff_event(
            request=request,
            action_type="tariff.new_version",
            target_type="tariffs.Tariff",
            target=new_version,
            target_id=str(new_version.pk),
            target_display=new_version.name,
            summary=f"Created a new version of {new_version.name} from {valid_from.isoformat()}.",
            metadata={
                "zev_id": str(new_version.zev_id),
                "source_version_id": str(source.pk),
                "closed_previous_on": (
                    window.predecessor_valid_to.isoformat()
                    if window.predecessor_valid_to else None
                ),
                "valid_to": window.valid_to.isoformat() if window.valid_to else None,
            },
        )
        return Response(
            TariffSerializer(new_version, context={'request': request}).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=['post'], url_path='duplicate')
    @transaction.atomic
    def duplicate(self, request, pk=None):
        """Copy this tariff under a new name, starting a separate series.

        Unlike ``new-version`` this does not touch the source's timeline: the
        copy is a different tariff that happens to start from the same numbers.
        """
        source = self._lock_for_write(self.get_object())
        name = str(request.data.get('name') or '').strip()
        if not name:
            return Response(
                {"name": [error_detail("A name is required.", "name_required")]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if name == source.name:
            return Response(
                {
                    "name": [
                        error_detail(
                            "Use new-version to add another version under the same name.",
                            "use_new_version",
                        )
                    ]
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        valid_from_raw = request.data.get('valid_from')
        valid_from = (
            _parse_required_date(valid_from_raw, 'valid_from') if valid_from_raw
            else source.valid_from
        )

        copy = Tariff(
            zev_id=source.zev_id,
            name=name,
            category=source.category,
            billing_mode=source.billing_mode,
            energy_type=source.energy_type,
            split_key=source.split_key,
            fixed_price_chf=source.fixed_price_chf,
            notes=source.notes,
            valid_from=valid_from,
            # The end date belongs to the source's timeline: a copy that
            # starts after it would end before it begins.
            valid_to=(
                source.valid_to
                if source.valid_to is None or source.valid_to >= valid_from
                else None
            ),
            dynamic_source=source.dynamic_source,
            **_copied_pricing(source),
        )
        _apply_price_overrides(copy, request.data)
        _save_or_400(copy)
        _copy_or_replace_periods(source, copy, request.data.get('periods'))

        _record_tariff_event(
            request=request,
            action_type="tariff.duplicate",
            target_type="tariffs.Tariff",
            target=copy,
            target_id=str(copy.pk),
            target_display=copy.name,
            summary=f"Duplicated tariff {source.name} as {copy.name}.",
            metadata={"zev_id": str(copy.zev_id), "source_id": str(source.pk)},
        )
        return Response(
            TariffSerializer(copy, context={'request': request}).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=['post'], url_path='rename-series')
    @transaction.atomic
    def rename_series(self, request, pk=None):
        """Rename every version of this tariff at once.

        The name is what groups versions, so renaming a single version would
        silently fork the series and leave a hole in the original timeline.
        Renaming is therefore only offered for the series as a whole.
        """
        source = self._lock_for_write(self.get_object())
        name = str(request.data.get('name') or '').strip()
        if not name:
            return Response(
                {"name": [error_detail("A name is required.", "name_required")]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        old_name = source.name
        if name == old_name:
            return Response(
                TariffSerializer(source, context={'request': request}).data,
                status=status.HTTP_200_OK,
            )

        versions = list(Tariff.objects.filter(zev_id=source.zev_id, name=old_name))
        clash = Tariff.objects.filter(zev_id=source.zev_id, name=name).exclude(
            pk__in=[version.pk for version in versions]
        )
        if clash.exists():
            return Response(
                {
                    "name": [
                        error_detail(
                            f'A tariff named "{name}" already exists in this ZEV.',
                            "name_exists",
                            name=name,
                        )
                    ]
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # bulk_update bypasses full_clean() deliberately: renaming the whole
        # series preserves every invariant, but validating each row against
        # its not-yet-renamed siblings would report a false name clash.
        for version in versions:
            version.name = name
        Tariff.objects.bulk_update(versions, ['name'])

        _record_tariff_event(
            request=request,
            action_type="tariff.rename_series",
            target_type="tariffs.Tariff",
            target=source,
            target_id=str(source.pk),
            target_display=name,
            summary=f'Renamed tariff series "{old_name}" to "{name}".',
            changes={"name": {"before": old_name, "after": name}},
            metadata={"zev_id": str(source.zev_id), "versions_renamed": len(versions)},
        )
        source.refresh_from_db()
        return Response(TariffSerializer(source, context={'request': request}).data)


@extend_schema(parameters=[ZEV_FILTER], methods=["GET", "PUT", "PATCH", "DELETE"])
class TariffPeriodViewSet(_TariffWriteViewSet):
    """Each band belongs to one tariff version. Times use the local clock."""


    queryset = TariffPeriod.objects.none()  # Model for OpenAPI. get_queryset scopes each request.
    serializer_class = TariffPeriodSerializer
    zev_lookup = "tariff__zev"
    participant_path = None
    scope_parent_path = ("tariff", "zev")

    audit_action_category = AuditActionCategory.TARIFF
    audit_action_type = "tariff_period.update"
    audit_target_type = "tariffs.TariffPeriod"

    def get_audit_target_display(self, instance):
        return instance.period_type

    def get_audit_summary(self, instance):
        return f"Updated tariff period {instance.period_type} for tariff {instance.tariff.name}."

    def get_queryset(self):
        return self.scope_queryset(TariffPeriod.objects.all())

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        self._lock_for_write(data=request.data)
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        period = super().perform_create(serializer)
        _record_period_created(self.request, period)

    @transaction.atomic
    def perform_destroy(self, instance):
        instance = self._lock_for_write(instance)
        period_id = str(instance.pk)
        period_type = instance.period_type
        tariff_name = instance.tariff.name
        instance.delete()
        _record_tariff_event(
            request=self.request,
            action_type="tariff_period.delete",
            target_type="tariffs.TariffPeriod",
            target_id=period_id,
            target_display=period_type,
            summary=f"Deleted tariff period {period_type} for tariff {tariff_name}.",
        )


def _tariffs_using_source(source_id):
    return Tariff.objects.filter(Q(dynamic_source_id=source_id) | Q(rmp_source_id=source_id))


class DynamicTariffSourceViewSet(TariffErrorResponseMixin, viewsets.ReadOnlyModelViewSet):
    """Manage global shared sources and inspect the prices they materialize."""

    tariff_error_statuses = {"recheck": (409,), "destroy": (409,), "clear_prices": (409,), "fetch": (503,)}
    serializer_class = DynamicTariffSourceSerializer
    permission_classes = [IsAuthenticated, HasZevAccess]

    def get_queryset(self):
        point_counts = (
            DynamicPricePoint.objects.filter(source_id=OuterRef("pk"))
            .order_by()
            .values("source_id")
            .annotate(total=Count("pk"))
            .values("total")
        )
        # One group across both links: the same ZEV can use the reference
        # directly on an earlier floor version and for the premium later.
        usage = (
            _tariffs_using_source(OuterRef("pk")).order_by()
            .values(group=Value(1))
            .annotate(tariff_count=Count("pk"), zev_count=Count("zev_id", distinct=True))
        )
        return DynamicTariffSource.objects.annotate(
            point_count=Coalesce(Subquery(point_counts), 0, output_field=IntegerField()),
            linked_tariff_count=Subquery(usage.values("tariff_count")),
            linked_zev_count=Subquery(usage.values("zev_count")),
        )

    def _require_admin(self, request):
        if not request.user.is_admin:
            raise PermissionDenied(
                error_detail(
                    "Only administrators can operate shared price sources.",
                    "admin_source",
                )
            )

    def _require_source_reader(self, request, source):
        if request.user.is_admin:
            return
        if not _tariffs_using_source(source.pk).filter(zev_id__in=access.viewable_zev_ids(request.user)).exists():
            raise PermissionDenied(
                error_detail(
                    "This price history is only available through a tariff in your ZEV.",
                    "history_access",
                )
            )

    def create(self, request, *args, **kwargs):
        serializer = DynamicTariffSourceWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            source, created, warnings = create_or_reuse_source(**serializer.validated_data)
        except (TariffFetchError, DynamicTariffResponseError, PriceSeriesConflict) as exc:
            raise DRFValidationError({"url": [exception_detail(exc)]}) from exc

        if created:
            _record_tariff_event(
                request=request,
                action_type="tariff.dynamic_source_create",
                target_type="tariffs.DynamicTariffSource",
                target=source,
                target_id=str(source.pk),
                target_display=source.label,
                summary=f"Created dynamic tariff source {source.label}.",
                metadata={
                    "api_version": source.api_version,
                    "tariff_type": source.tariff_type,
                    "warnings": warnings,
                },
            )
        source = self.get_queryset().get(pk=source.pk)
        return Response(
            {
                **DynamicTariffSourceSerializer(source, context={"request": request}).data,
                # Units the endpoint publishes but this source cannot bill —
                # a demand charge, a fixed fee riding beside the requested
                # energy component. Empty when the source was reused rather
                # than freshly probed.
                "warnings": warnings,
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @action(detail=False, methods=["post"], url_path="discover")
    def discover(self, request):
        serializer = DynamicSourceDiscoverySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            result = discover_endpoint(**serializer.validated_data)
        except (TariffFetchError, DynamicTariffResponseError) as exc:
            raise DRFValidationError({"url": [exception_detail(exc)]}) from exc
        return Response({
            "api_version": result.api_version,
            "version_detected": result.version_detected,
            "components_discovered": result.components_discovered,
            "components": [
                {
                    "tariff_type": item.tariff_type,
                    "tariff_name": item.tariff_name,
                    "aggregated_tariff_types": list(aggregated_tariff_types(
                        result.api_version, item.tariff_type
                    )),
                }
                for item in result.components
            ],
        })

    @action(detail=True, methods=["post"], url_path="recheck")
    def recheck(self, request, pk=None):
        """Re-probe this source's own endpoint to correct discovered capabilities.

        ``supports_range`` in particular can be under-detected at creation
        time (see ``recheck_source_capabilities``), and identity fields
        cannot be edited afterwards — so without this, a wrongly-negative
        detection had no way back except deleting and recreating the source.
        """
        self._require_admin(request)
        source = self.get_object()
        before_supports_range = source.supports_range
        with dynamic_source_lock(source.pk) as acquired:
            if not acquired:
                return _source_busy_response()
            try:
                source, warnings = recheck_source_capabilities(source)
            except (TariffFetchError, DynamicTariffResponseError) as exc:
                raise DRFValidationError({"url": [exception_detail(exc)]}) from exc

        _record_tariff_event(
            request=request,
            action_type="tariff.dynamic_source_recheck",
            target_type="tariffs.DynamicTariffSource",
            target=source,
            target_id=str(source.pk),
            target_display=source.label,
            summary=(
                f"Re-checked capabilities for {source.label}: "
                f"supports_range {before_supports_range} → {source.supports_range}."
            ),
            metadata={
                "request_mode": source.request_mode,
                "supports_range": source.supports_range,
                "warnings": warnings,
            },
        )
        source = self.get_queryset().get(pk=source.pk)
        return Response({
            **DynamicTariffSourceSerializer(source, context={"request": request}).data,
            "warnings": warnings,
        })

    def partial_update(self, request, *args, **kwargs):
        self._require_admin(request)
        source = self.get_object()
        before = {
            field: getattr(source, field)
            for field in (
                "label", "url", "api_version", "tariff_type", "tariff_name", "enabled"
            )
        }
        serializer = DynamicTariffSourceWriteSerializer(
            source, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        after = {field: getattr(source, field) for field in before}
        changes = {
            field: {"before": before[field], "after": after[field]}
            for field in before
            if before[field] != after[field]
        }
        _record_tariff_event(
            request=request,
            action_type="tariff.dynamic_source_update",
            target_type="tariffs.DynamicTariffSource",
            target=source,
            target_id=str(source.pk),
            target_display=source.label,
            summary=f"Updated dynamic tariff source {source.label}.",
            changes=changes,
        )
        source = self.get_queryset().get(pk=source.pk)
        return Response(DynamicTariffSourceSerializer(source).data)

    @action(detail=True, methods=["get"], url_path="prices")
    def prices(self, request, pk=None):
        source = self.get_object()
        self._require_source_reader(request, source)
        query = DynamicPriceHistoryQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)

        # The 31-day cap exists so a quarter-hourly VSE series can't be asked
        # for thousands of points at once. A BFE reference-price point covers
        # a whole quarter (or month) — the entire published history is a few
        # dozen rows — so the same volume reason to cap it does not apply.
        max_days = MAX_PRICE_HISTORY_DAYS_BY_API_VERSION.get(source.api_version, DEFAULT_MAX_PRICE_HISTORY_DAYS)
        # Both query dates count towards the limit.
        default_span = max_days - 1 if source.api_version == DynamicApiVersion.BFE_RMP else 6

        date_to = query.validated_data.get("date_to", timezone.localdate())
        date_from = query.validated_data.get("date_from", date_to - timedelta(days=default_span))
        if date_from > date_to:
            raise DRFValidationError(
                {
                    "date_to": [
                        error_detail(
                            "date_to must be on or after date_from.", "date_range"
                        )
                    ]
                }
            )
        if (date_to - date_from).days >= max_days:
            raise DRFValidationError(
                {
                    "date_to": [
                        error_detail(
                            f"Price history is limited to {max_days} days.",
                            "history_limit",
                            count=max_days,
                        )
                    ]
                }
            )

        window_start, window_end = period_window(date_from, date_to)
        points = source.points.filter(
            valid_to__gt=window_start, valid_from__lt=window_end
        ).order_by("valid_from")
        aggregates = points.aggregate(
            count=Count("pk"),
            minimum=Min("price_chf_per_kwh"),
            maximum=Max("price_chf_per_kwh"),
            average=Avg("price_chf_per_kwh"),
            negative_count=Count("pk", filter=Q(price_chf_per_kwh__lt=0)),
        )
        gaps = coverage_gaps(source, window_start, window_end)
        return Response({
            "source": str(source.pk),
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat(),
            "stats": {
                "point_count": aggregates["count"],
                "minimum_chf_per_kwh": (
                    str(aggregates["minimum"]) if aggregates["minimum"] is not None else None
                ),
                "maximum_chf_per_kwh": (
                    str(aggregates["maximum"]) if aggregates["maximum"] is not None else None
                ),
                "average_chf_per_kwh": (
                    str(aggregates["average"]) if aggregates["average"] is not None else None
                ),
                "negative_count": aggregates["negative_count"],
                "gap_count": len(gaps),
            },
            "gaps": [
                {"from": gap_start.isoformat(), "to": gap_end.isoformat()}
                for gap_start, gap_end in gaps
            ],
            "points": [
                {
                    "valid_from": point.valid_from.isoformat(),
                    "valid_to": point.valid_to.isoformat(),
                    "price_chf_per_kwh": str(point.price_chf_per_kwh),
                }
                for point in points
            ],
        })

    def _confirmed_payload(self, request, source):
        """Validate a destructive request, refusing a mistyped label.

        The label has to be read off the row being destroyed and typed back,
        which is what makes picking the wrong source out of a list hard.
        """
        serializer = DynamicSourceConfirmationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        expected = source.label.strip()
        if serializer.validated_data["confirmation"].strip() != expected:
            raise DRFValidationError(
                {
                    "confirmation": [
                        error_detail(
                            f'Type "{expected}" exactly to confirm.',
                            "confirmation_mismatch",
                            name=expected,
                        )
                    ]
                }
            )
        return serializer.validated_data

    def destroy(self, request, *args, **kwargs):
        """Remove an unused source; tariff and invoice provenance FKs protect it."""
        self._require_admin(request)
        source = self.get_object()
        payload = self._confirmed_payload(request, source)

        in_use = Response(
            {
                "detail": error_detail(
                    "This source is retained by a tariff or an invoice's price evidence, "
                    "including cancelled invoices. Disable automatic refreshes to retire it "
                    "while keeping its provenance.", "source_protected"
                )
            },
            status=status.HTTP_409_CONFLICT,
        )
        linked = source.linked_tariff_count
        if linked:
            zevs = source.linked_zev_count
            in_use.data["detail"] = error_detail(
                f"This source still prices {linked} {'tariff' if linked == 1 else 'tariffs'} "
                f"in {zevs} {'community' if zevs == 1 else 'communities'}. "
                "Repoint or remove those tariffs first.", "source_in_use",
                tariff_count=linked, community_count=zevs,
            )
            return in_use

        with dynamic_source_lock(source.pk) as acquired:
            if not acquired:
                return _source_busy_response()
            # Counted inside the lock so the number written to the audit trail
            # is the number actually destroyed.
            deleted_points = source.points.count()
            source_id = str(source.pk)
            label = source.label
            try:
                with transaction.atomic():
                    lock_sources([source.pk])
                    source.delete()
            except ProtectedError:
                # Django's PROTECT also catches links added after the usage count.
                return in_use

        _record_tariff_event(
            request=request,
            action_type="tariff.dynamic_source_delete",
            target_type="tariffs.DynamicTariffSource",
            target_id=source_id,
            target_display=label,
            summary=f"Deleted dynamic tariff source {label} and {deleted_points} price point(s).",
            reason=payload["reason"],
            metadata={"deleted_points": deleted_points},
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @prices.mapping.delete
    def clear_prices(self, request, pk=None):
        self._require_admin(request)
        source = self.get_object()
        payload = self._confirmed_payload(request, source)

        with dynamic_source_lock(source.pk) as acquired:
            if not acquired:
                return _source_busy_response()
            try:
                deleted = clear_source_points(source)
            except PriceSeriesConflict as exc:
                return Response(
                    {"detail": error_detail(str(exc), "prices_in_use")},
                    status=status.HTTP_409_CONFLICT,
                )

        _record_tariff_event(
            request=request,
            action_type="tariff.dynamic_source_clear",
            target_type="tariffs.DynamicTariffSource",
            target=source,
            target_id=str(source.pk),
            target_display=source.label,
            summary=f"Cleared {deleted} price point(s) from {source.label}.",
            reason=payload["reason"],
            metadata={"deleted_points": deleted},
        )
        return Response({"deleted_points": deleted})

    @action(detail=True, methods=["post"], url_path="fetch")
    def fetch(self, request, pk=None):
        self._require_admin(request)
        source = self.get_object()
        serializer = DynamicSourceFetchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        backfill = serializer.validated_data["backfill"]
        correlation_id = str(uuid4())
        try:
            task = fetch_dynamic_prices.delay(
                str(source.pk), backfill=backfill, correlation_id=correlation_id
            )
        except Exception:
            logger.exception("Could not queue a fetch for dynamic tariff source %s", source.pk)
            _record_tariff_event(
                request=request,
                action_type="tariff.dynamic_fetch",
                target_type="tariffs.DynamicTariffSource",
                target=source,
                target_id=str(source.pk),
                target_display=source.label,
                status=AuditEventStatus.FAILED,
                correlation_id=correlation_id,
                summary=f"Could not queue a dynamic tariff fetch for {source.label}.",
                metadata={"backfill": backfill},
            )
            return Response(
                {
                    "detail": error_detail(
                        "The fetch could not be queued. Try again shortly.",
                        "fetch_unavailable",
                    )
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        _record_tariff_event(
            request=request,
            action_type="tariff.dynamic_fetch",
            target_type="tariffs.DynamicTariffSource",
            target=source,
            target_id=str(source.pk),
            target_display=source.label,
            status=AuditEventStatus.QUEUED,
            correlation_id=correlation_id,
            summary=f"Queued a dynamic tariff fetch for {source.label}.",
            metadata={"backfill": backfill, "task_id": task.id},
        )
        return Response(
            {
                "task_id": task.id,
                "correlation_id": correlation_id,
                "backfill": backfill,
                "queued_at": timezone.now().isoformat(),
            },
            status=status.HTTP_202_ACCEPTED,
        )
