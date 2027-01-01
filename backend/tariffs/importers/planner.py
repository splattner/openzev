"""
Plans and applies a parsed VSE/AES tariff document against one ZEV's tariffs.

Kept apart from ``vse_json`` because the two answer different questions. The
parser asks "what does this document say?", which depends only on the
document. The planner asks "what would importing it do to *this* ZEV?", which
depends on what is already stored — whether the name is new, whether last
year's version has to be closed first, whether the document has already been
imported once.

That second question is where an import silently doubles somebody's bill, so
every candidate gets a status and a sentence explaining it *before* anything
is written, and the same planning code runs again inside the write
transaction against freshly read rows.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date

from django.db import IntegrityError, models, transaction
from django.db.models import Q
from django.core.exceptions import ValidationError as DjangoValidationError

from config.ui_notices import UiNotice, notice_data
from tariffs.dynamic.diagnostics import normalize_fetch_diagnostics
from tariffs.dynamic.discovery import SourceCapabilities, probe_source_configuration
from tariffs.dynamic.adapters import DynamicApiVersion
from tariffs.dynamic.components import aggregated_tariff_types
from tariffs.dynamic.storage import PriceSeriesConflict
from tariffs.dynamic.models import DynamicTariffSource, FetchStatus
from tariffs.dynamic.services import initialise_source_from_probe
from tariffs.dynamic.vse_v1 import DynamicTariffResponseError
from tariffs.models import BillingMode, Tariff, TariffPeriod, lock_tariff_writes
from tariffs.series import SERIES_FIELDS, plan_new_version
from tariffs.tasks import fetch_dynamic_prices

from .remote import TariffFetchError
from .vse_json import Candidate, ParsedDocument


class CandidateStatus(models.TextChoices):
    NEW = "new", "New tariff"
    NEW_VERSION = "new_version", "New version"
    DUPLICATE = "duplicate", "Duplicate"
    CONFLICT = "conflict", "Conflict"
    UNSUPPORTED = "unsupported", "Unsupported"


#: Statuses the apply step will act on. Everything else is reported and left
#: alone — re-running an import must not rewrite what is already live.
APPLICABLE_STATUSES = frozenset({CandidateStatus.NEW, CandidateStatus.NEW_VERSION})


@dataclass(frozen=True)
class Selection:
    """One ticked row of the preview.

    ``billing_mode`` carries the user's answer to the one question the
    published document cannot answer — see ``FEE_BILLING_MODE_OPTIONS``.
    ``None`` means "whatever the candidate proposed".
    """

    key: str
    billing_mode: str | None = None
    dynamic_tariff_name: str | None = None


@dataclass
class PlannedCandidate:
    candidate: Candidate
    status: str
    detail: str
    #: Date the existing predecessor version would be closed on, if any.
    closes_predecessor_on: date | None = None
    #: The end date the new tariff would actually get, which is the document's
    #: end date unless a later version already exists and caps it earlier.
    effective_valid_to: date | None = None
    #: Name the created version takes. Differs from the candidate's own name
    #: when the series was matched on provenance and has since been renamed —
    #: versions of a series share a name, so the existing one wins.
    series_name: str = ""

    @property
    def is_applicable(self) -> bool:
        return self.status in APPLICABLE_STATUSES


@dataclass
class ImportReport:
    created: list[dict] = field(default_factory=list)
    skipped: list[dict] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)


def _resolve_series(candidate: Candidate, tariffs: list[Tariff]) -> tuple[list[Tariff], str]:
    """The versions of the series this candidate belongs to, and their name.

    Provenance first: a tariff imported from the same published component is
    the same series even if its name has changed since — on either side. The
    derived name cannot express that, which is how a rename used to fork a
    second series and start billing both.

    Falls back to the name for tariffs entered by hand, and for anything
    imported before provenance was recorded.
    """
    if candidate.source_component and candidate.source_series_name:
        matched = [
            tariff for tariff in tariffs
            if tariff.source_component == candidate.source_component
            and tariff.source_series_name == candidate.source_series_name
        ]
        if matched:
            # Versions share a name, so the one already in use wins.
            return matched, matched[0].name
    return [tariff for tariff in tariffs if tariff.name == candidate.name], candidate.name


def _series_candidates(zev_id, candidates: list[Candidate]):
    """Every tariff that could be a version of one of these candidates."""
    lookup = Q(name__in={candidate.name for candidate in candidates})
    if any(c.billing_mode == BillingMode.DEMAND for c in candidates):
        lookup |= Q(billing_mode=BillingMode.DEMAND)
    sourced = [c for c in candidates if c.source_component and c.source_series_name]
    if sourced:
        lookup |= Q(
            source_component__in={c.source_component for c in sourced},
            source_series_name__in={c.source_series_name for c in sourced},
        )
    return list(Tariff.objects.filter(zev_id=zev_id).filter(lookup))


def _plan_one(
    candidate: Candidate, versions: list[Tariff], *, series_name: str = "",
    billing_mode_was_chosen: bool = False,
) -> PlannedCandidate:
    """Status one candidate against the versions of its series that exist.

    ``series_name`` is the name the created version must take — the existing
    series' name when it was matched on provenance, which may no longer be the
    one the document derives.

    ``billing_mode_was_chosen`` says the user answered the billing-mode
    question for this row, which decides what a mismatch against the existing
    series means: an unanswered one is matched to the series, an answered one
    is a conflict rather than something to quietly overrule.
    """
    series_name = series_name or candidate.name
    if not candidate.is_importable:
        return PlannedCandidate(
            candidate, CandidateStatus.UNSUPPORTED, candidate.blocked_reason or "",
            series_name=series_name,
        )

    if not versions:
        return PlannedCandidate(
            candidate, CandidateStatus.NEW,
            UiNotice("Creates a new tariff.", "tariff_new"),
            effective_valid_to=candidate.valid_to,
            series_name=series_name,
        )

    # Same name and same start date is the same version: re-importing last
    # year's document must not raise, and must not touch what is live.
    if any(version.valid_from == candidate.valid_from for version in versions):
        return PlannedCandidate(
            candidate, CandidateStatus.DUPLICATE,
            UiNotice(
                f"A version of this tariff already starts on {candidate.valid_from.isoformat()}; "
                "it has been imported before and is left untouched.",
                "tariff_duplicate",
                date=candidate.valid_from.isoformat(),
            ),
            series_name=series_name,
        )

    # Versions of one tariff must agree on what the tariff *is* — the model
    # enforces it, so catching it here turns a 500-shaped validation error into
    # a sentence the user can act on.
    reference = versions[0]
    matched_billing_mode: str | None = None
    for series_field in SERIES_FIELDS:
        mine = getattr(candidate, series_field)
        theirs = getattr(reference, series_field)
        if mine == theirs:
            continue

        # ``billing_mode`` is the one series field the document does not
        # decide: for a fee the user picks it on first import, and the document
        # carries no record of what they picked. So the same document
        # re-imported a year later proposes the default again and would
        # deadlock against the choice already made — the row went to CONFLICT,
        # which the preview renders as unselectable, disabling the very
        # dropdown that could have resolved it. Match the series instead, as
        # long as this candidate can be imported that way at all.
        if (
            series_field == "billing_mode"
            and not billing_mode_was_chosen
            and theirs in candidate.billing_mode_options
        ):
            candidate = replace(candidate, billing_mode=theirs)
            matched_billing_mode = theirs
            continue

        if series_field == "billing_mode" and billing_mode_was_chosen:
            return PlannedCandidate(
                candidate, CandidateStatus.CONFLICT,
                UiNotice(
                    f'A tariff named "{candidate.name}" already exists in this ZEV billed as '
                    f"{theirs!r}. Versions of one tariff must agree on that, so it cannot be "
                    f"imported as {mine!r}. Choose {theirs!r}, or rename one of them.",
                    "tariff_mode_conflict",
                    name=candidate.name,
                    existing=str(theirs),
                    requested=str(mine),
                ),
                series_name=series_name,
            )

        return PlannedCandidate(
            candidate, CandidateStatus.CONFLICT,
            UiNotice(
                f'A tariff named "{candidate.name}" already exists in this ZEV with '
                f"{series_field}={theirs!r}, but the document maps it to {mine!r}. "
                "Rename one of them before importing.",
                "tariff_conflict",
                name=candidate.name,
                field=series_field,
                existing=str(theirs),
                requested=str(mine),
            ),
            series_name=series_name,
        )

    window = plan_new_version(versions, candidate.valid_from)
    valid_to = candidate.valid_to
    if window.valid_to is not None and (valid_to is None or window.valid_to < valid_to):
        valid_to = window.valid_to

    detail = (
        f'Adds a new version to "{series_name}".' if series_name != candidate.name
        else "Adds a new version to the existing tariff."
    )
    if matched_billing_mode is not None:
        # Say so rather than let the dropdown quietly disagree with the
        # document the reader is comparing it against.
        detail += (
            f" Billed as {matched_billing_mode!r} to match the versions already here,"
            " not as the document proposes."
        )
    if window.predecessor_valid_to is not None:
        detail += f" The previous version is closed on {window.predecessor_valid_to.isoformat()}."
    if valid_to != candidate.valid_to:
        detail += f" The end date is capped at {valid_to.isoformat()} by a later version."

    return PlannedCandidate(
        candidate, CandidateStatus.NEW_VERSION, UiNotice(
            detail,
            "tariff_new_version",
            name=series_name,
            mode=matched_billing_mode or "",
            previous_end=window.predecessor_valid_to.isoformat() if window.predecessor_valid_to else "",
            end=valid_to.isoformat() if valid_to and valid_to != candidate.valid_to else "",
        ),
        closes_predecessor_on=window.predecessor_valid_to,
        effective_valid_to=valid_to,
        series_name=series_name,
    )


def _plan_against_zev(candidate, tariffs, *, billing_mode_was_chosen=False):
    versions, name = _resolve_series(candidate, tariffs)
    planned = _plan_one(candidate, versions, series_name=name, billing_mode_was_chosen=billing_mode_was_chosen)
    if candidate.billing_mode == BillingMode.DEMAND and planned.is_applicable:
        for tariff in tariffs:
            if tariff.billing_mode != BillingMode.DEMAND:
                continue
            if tariff.name == name:
                if not planned.closes_predecessor_on or tariff.valid_from >= candidate.valid_from:
                    continue
                if not any(key >= candidate.valid_from.isoformat() for key in tariff.demand_months):
                    continue
            elif tariff.valid_from > (planned.effective_valid_to or date.max) or (
                tariff.valid_to and tariff.valid_to < candidate.valid_from
            ):
                continue
            return PlannedCandidate(
                candidate, CandidateStatus.CONFLICT,
                UiNotice("Another demand rate or confirmation covers these dates.", "demand_overlap"),
                series_name=name,
            )
    return planned


def plan_import(zev_id, document: ParsedDocument) -> list[PlannedCandidate]:
    """Status every candidate against the tariffs this ZEV already has."""
    tariffs = _series_candidates(zev_id, document.candidates)
    return [_plan_against_zev(candidate, tariffs) for candidate in document.candidates]


def _notes_with_provenance(candidate: Candidate, source_url: str, imported_on: date) -> str:
    origin = f"Source: {source_url}" if source_url else "Source: uploaded document"
    return f"{candidate.notes}\n{origin} (imported {imported_on.isoformat()})".strip()


@dataclass(frozen=True)
class _DynamicSourcePlan:
    natural_key: dict
    capabilities: SourceCapabilities
    warnings: list[str]


def _reused_source_warnings(source: DynamicTariffSource) -> list[str]:
    if not source.enabled:
        return [UiNotice(
            "The reused dynamic price source is disabled and will not refresh on schedule.",
            "source_disabled",
            name=source.label,
        )]
    if source.last_fetch_status == FetchStatus.FAILED:
        detail = f": {source.last_fetch_error}" if source.last_fetch_error else "."
        return [UiNotice(
            f"The reused dynamic price source is currently failing{detail}",
            "source_fetch_failed",
            name=source.label,
            diagnostics=normalize_fetch_diagnostics(source.last_fetch_diagnostics),
        )]
    if source.last_success_at is None:
        return [UiNotice(
            "The reused dynamic price source has not completed a successful fetch yet.",
            "source_not_fetched",
            name=source.label,
        )]
    return []


def _error_notice(exc):
    if notice_data(exc):
        return exc.args[0]
    cause = exc if getattr(exc, "code", None) else exc.__cause__
    diagnostics = normalize_fetch_diagnostics([{
        "code": getattr(cause, "code", None), "params": getattr(cause, "params", {}),
    }])
    if diagnostics:
        entry = diagnostics[0]
        return UiNotice(str(exc), entry["code"], **entry["params"])
    return str(exc)


def _prepare_dynamic_source(candidate: Candidate, tariff_name: str | None) -> _DynamicSourcePlan:
    """Probe the explicit product choice before matching a versioned source identity."""
    if tariff_name is None:
        raise ValueError(UiNotice(
            "Choose a dynamic product, or explicitly confirm the endpoint default with an empty product name.",
            "product_selection_required",
        ))
    try:
        capabilities = probe_source_configuration(
            candidate.dynamic_url,
            tariff_type=candidate.dynamic_tariff_type,
            tariff_name=tariff_name,
        )
    except (TariffFetchError, ValueError) as exc:
        raise ValueError(
            f"Could not fetch the dynamic price at {candidate.dynamic_url}: {exc}"
        ) from exc

    natural_key = {
        "url": candidate.dynamic_url, "api_version": capabilities.api_version,
        "tariff_type": candidate.dynamic_tariff_type,
        "tariff_name": capabilities.tariff_name or tariff_name,
    }
    warnings = list(capabilities.warnings)
    exact = aggregated_tariff_types(capabilities.api_version, candidate.dynamic_tariff_type)
    if exact:
        # The preview could only warn about the version-independent
        # intersection; the probe pinned the version, so upgrade to exact.
        version_label = DynamicApiVersion(capabilities.api_version).label
        warnings.append(
            UiNotice(
                f"The dynamic {candidate.dynamic_tariff_type} component already "
                f"includes {', '.join(exact)} on this endpoint ({version_label}). "
                "Do not bill those components again as separate tariffs.",
                "components_included_exact",
                tariff_type=candidate.dynamic_tariff_type,
                components=", ".join(exact),
                version=version_label,
            )
        )

    return _DynamicSourcePlan(natural_key, capabilities, warnings)


def _write_dynamic_source(
    candidate: Candidate, plan: _DynamicSourcePlan
) -> tuple[DynamicTariffSource, bool, list[str]]:
    """Write a prepared source inside the caller's tariff transaction."""
    capabilities = plan.capabilities
    label = f"{candidate.source_tariff_name} — {candidate.dynamic_tariff_type}"
    source, created = DynamicTariffSource.objects.get_or_create(
        **plan.natural_key,
        defaults={
            "request_mode": capabilities.request_mode,
            "query_tariff_type": capabilities.query_tariff_type,
            "supports_range": capabilities.supports_range,
            "enabled": True,
            "label": label[:199] + "…" if len(label) > 200 else label,
        },
    )
    if created:
        initialise_source_from_probe(source, capabilities)
        warnings = list(plan.warnings)
        if len(label) > 200:
            warnings.append(UiNotice("The source label was too long and has been shortened.", "name_shortened"))
        return source, True, warnings
    return source, False, [*plan.warnings, *_reused_source_warnings(source)]


def _create(
    zev, planned: PlannedCandidate, source_url: str, imported_on: date,
    dynamic_source: DynamicTariffSource | None = None,
) -> Tariff:
    candidate = planned.candidate
    # Versions of a series share a name, so a series matched on provenance
    # keeps the name it answers to rather than reverting to the document's.
    name = planned.series_name or candidate.name

    if planned.closes_predecessor_on is not None:
        # Truncate first: saving the new version while the predecessor still
        # covers this date would trip the overlap guard in Tariff.clean.
        predecessor = (
            Tariff.objects.filter(
                zev=zev, name=name, valid_from__lt=candidate.valid_from
            )
            .order_by("-valid_from")
            .first()
        )
        if predecessor is not None:
            predecessor.valid_to = planned.closes_predecessor_on
            predecessor.save(update_fields=["valid_to", "updated_at"])

    tariff = Tariff(
        zev=zev,
        name=name,
        category=candidate.category,
        billing_mode=candidate.billing_mode,
        energy_type=candidate.energy_type,
        fixed_price_chf=candidate.fixed_price_chf,
        price_chf_per_kw=candidate.price_chf_per_kw,
        published_power=candidate.published_power,
        valid_from=candidate.valid_from,
        valid_to=planned.effective_valid_to,
        notes=_notes_with_provenance(candidate, source_url, imported_on),
        source_component=candidate.source_component,
        source_series_name=candidate.source_series_name,
        dynamic_source=dynamic_source,
    )
    tariff.save()

    if dynamic_source is None:
        TariffPeriod.objects.bulk_create([
            TariffPeriod(
                tariff=tariff,
                period_type=period.period_type,
                label=period.label,
                price_chf_per_kwh=period.price_chf_per_kwh,
                time_from=period.time_from,
                time_to=period.time_to,
                weekdays=period.weekdays,
                months=period.months,
            )
            for period in candidate.periods
        ])
    return tariff


def _with_chosen_billing_mode(candidate: Candidate, chosen: str | None) -> Candidate:
    """Apply the user's billing-mode answer, refusing anything not offered.

    The candidate's own ``billing_mode_options`` is the allowlist, so what the
    preview rendered and what the write path accepts are the same list. An
    energy candidate offers nothing, and an override on one is refused rather
    than quietly ignored — silently billing per kWh what somebody asked to be
    billed monthly is exactly the kind of thing this feature must not do.
    """
    if chosen is None or chosen == candidate.billing_mode:
        return candidate
    if chosen not in candidate.billing_mode_options:
        raise ValueError(
            f"{chosen!r} is not a billing mode this tariff can be imported as. "
            f"Offered: {', '.join(candidate.billing_mode_options) or 'none'}."
        )
    return replace(candidate, billing_mode=chosen)


def apply_import(*, zev, document: ParsedDocument, selections: list[Selection], source_url: str,
                 imported_on: date) -> tuple[ImportReport, list[Tariff]]:
    """Create the selected candidates, one savepoint each.

    Per-candidate savepoints rather than one transaction for the lot: a
    document that fails on one customer group should still deliver the tariffs
    the ZEV actually uses, which is the same reason parsing is per-entry.
    """
    report = ImportReport()
    created: list[Tariff] = []

    by_key = {candidate.key: candidate for candidate in document.candidates}

    chosen = {selection.key for selection in selections}
    demands = [
        c for key, c in by_key.items()
        if key in chosen and c.billing_mode == BillingMode.DEMAND and c.is_importable
    ]
    for selection in selections:
        if selection.key not in by_key:
            report.errors.append({
                "name": selection.key,
                "error": UiNotice("This tariff is no longer in the document. Run the preview again.", "import_changed"),
            })
            continue

        try:
            candidate = _with_chosen_billing_mode(by_key[selection.key], selection.billing_mode)
            if candidate.billing_mode == BillingMode.DEMAND and selection.dynamic_tariff_name is not None:
                raise ValueError(UiNotice("Demand cannot use a dynamic product.", "demand_unsupported"))
        except ValueError as exc:
            report.errors.append({"name": by_key[selection.key].name, "error": _error_notice(exc)})
            continue

        # Re-read the series per candidate rather than planning against a list
        # loaded once up front: the preview the user looked at may be minutes
        # old, another session may have added a version since, and each
        # candidate this loop writes changes the timeline the next one plans
        # against.
        if candidate.billing_mode == BillingMode.DEMAND and any(
            c.key != candidate.key and c.valid_from <= (candidate.valid_to or date.max)
            and candidate.valid_from <= (c.valid_to or date.max) for c in demands
        ):
            report.errors.append({
                "name": candidate.name, "error": UiNotice("Select just one demand rate per month.", "demand_overlap"),
            })
            continue
        planned = _plan_against_zev(
            candidate, _series_candidates(zev.id, [candidate]),
            billing_mode_was_chosen=selection.billing_mode is not None,
        )
        if not planned.is_applicable:
            report.skipped.append({"name": candidate.name, "reason": planned.detail})
            continue

        # Probe before the write transaction; source reuse is resolved inside it.
        dynamic_plan = None
        if candidate.dynamic_url:
            try:
                dynamic_plan = _prepare_dynamic_source(candidate, selection.dynamic_tariff_name)
            except ValueError as exc:
                report.errors.append({"name": candidate.name, "error": _error_notice(exc)})
                continue

        try:
            with transaction.atomic():
                if candidate.billing_mode == BillingMode.DEMAND:
                    lock_tariff_writes(zev.id)
                    planned = _plan_against_zev(candidate, _series_candidates(zev.id, [candidate]))
                    if not planned.is_applicable:
                        report.skipped.append({"name": candidate.name, "reason": planned.detail})
                        continue
                dynamic_source = None
                dynamic_source_created = False
                dynamic_source_warnings: list[str] = []
                if dynamic_plan is not None:
                    (
                        dynamic_source,
                        dynamic_source_created,
                        dynamic_source_warnings,
                    ) = _write_dynamic_source(candidate, dynamic_plan)
                tariff = _create(zev, planned, source_url, imported_on, dynamic_source=dynamic_source)
        except DjangoValidationError as exc:
            report.errors.append({
                "name": candidate.name,
                "error": "; ".join(exc.messages),
            })
            continue
        except IntegrityError:
            # No .messages here (ValidationError only); args hold raw
            # constraint detail, so never show them to the operator.
            report.errors.append({
                "name": candidate.name,
                "error": UiNotice("This tariff could not be stored (a database constraint was violated). Run the preview again.", "tariff_save_failed"),
            })
            continue
        except (PriceSeriesConflict, DynamicTariffResponseError) as exc:
            # Probe points that cannot be stored (duplicate starts,
            # overlaps). The transaction rolled tariff and source back.
            report.errors.append({"name": candidate.name, "error": _error_notice(exc)})
            continue

        if dynamic_source_created:
            # Queue only after the tariff write commits. In production this
            # callback runs as the per-candidate atomic block closes; under an
            # outer transaction (including tests) it correctly waits for that
            # transaction too. A source reused by another ZEV already has its
            # stored history and stays on the four-hour refresh schedule.
            source_id = str(dynamic_source.pk)
            transaction.on_commit(
                lambda source_id=source_id: fetch_dynamic_prices.delay(source_id, backfill=True),
                robust=True,
            )

        created.append(tariff)
        report.created.append({
            "name": tariff.name,
            "category": tariff.category,
            "billing_mode": tariff.billing_mode,
            "valid_from": tariff.valid_from.isoformat(),
            "valid_to": tariff.valid_to.isoformat() if tariff.valid_to else None,
            "dynamic": tariff.dynamic_source_id is not None,
            # Units the newly probed source publishes but cannot bill (a
            # demand charge, a fixed fee riding beside the requested energy
            # component) — empty when the source was reused, since nothing
            # was probed for this import.
            "dynamic_source_warnings": dynamic_source_warnings,
        })

    return report, created
