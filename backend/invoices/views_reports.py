"""Reports for accounts with community read access.

These endpoints return single documents or JSON. Whole-ZEV statement ZIPs
use asynchronous exports (ADR 0017). Participants read issued copies in
their document inbox (ADR 0045).
"""

from datetime import MAXYEAR, MINYEAR, date

from django.core.exceptions import ValidationError
from django.http import HttpResponse
from config.api_errors import ApiErrorSerializer
from config.http import content_disposition
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import HasZevAccess
from allocation.errors import AllocationError
from metering.analysis_inputs import analysis_error
from zev import access
from zev.models import Participant, Zev
from zev.parties import issuer_on

from .annual_report import build_annual_report
from .annual_statement import generate_annual_statement_pdf
from .ancillary_workbook import ancillary_workbook
from .financial_summary import generate_financial_summary_pdf
from .tariff_overview import generate_tariff_overview_pdf
from .views_readiness import parse_explicit_period


def _parse_year(year_raw: str | None) -> tuple[int | None, Response | None]:
    """Return ``(year, None)`` or ``(None, error response)``.

    The upper bound is ``MAXYEAR - 1`` because the report builders construct
    ``datetime(year + 1, 1, 1)`` as the exclusive end of the period. Without
    the range check an out-of-range year reaches that call and raises
    ValueError from inside PDF generation, i.e. a 500 on a query parameter.
    """
    if not year_raw:
        return None, Response({"error": "year is required."}, status=status.HTTP_400_BAD_REQUEST)
    try:
        year = int(year_raw)
    except ValueError:
        return None, Response({"error": "year must be a number."}, status=status.HTTP_400_BAD_REQUEST)

    if not MINYEAR <= year <= MAXYEAR - 1:
        return None, Response(
            {"error": f"year must be between {MINYEAR} and {MAXYEAR - 1}."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return year, None


def _parse_as_of(as_of_raw: str | None) -> tuple[date | None, Response | None]:
    """Return ``(date, None)`` or ``(None, error response)``.

    ``None`` for ``as_of_raw`` is a valid result (the caller then defaults to
    today) — only an unparseable value is an error.
    """
    if not as_of_raw:
        return None, None
    try:
        return date.fromisoformat(as_of_raw), None
    except ValueError:
        return None, Response(
            {"error": "as_of must be YYYY-MM-DD."}, status=status.HTTP_400_BAD_REQUEST
        )


def _get_authorised_zev(request, zev_id) -> tuple[Zev | None, Response | None]:
    """Return the ZEV, 404 for an unknown or malformed ID, or 403 without read access.

    Admins can read any ZEV. Managers and viewers can read their own communities.
    """
    try:
        zev = Zev.objects.get(pk=zev_id)
    except (Zev.DoesNotExist, ValidationError):
        # ValidationError is what the UUID primary key raises for a malformed
        # id; to a caller that is indistinguishable from naming one that does
        # not exist, so report it the same way rather than crashing.
        return None, Response({"error": "ZEV not found."}, status=status.HTTP_404_NOT_FOUND)

    if not access.can_view(request.user, zev):
        return None, Response({"error": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

    return zev, None


def _get_participant_in_zev(participant_id, zev) -> tuple[Participant | None, Response | None]:
    """Fetch ``participant_id`` scoped to ``zev``.

    Scoping to the ZEV is what stops a caller authorised for one ZEV from
    naming a participant of another. A malformed id is reported as not-found
    for the same reason as in :func:`_get_authorised_zev`.
    """
    try:
        return Participant.objects.get(pk=participant_id, zev=zev), None
    except (Participant.DoesNotExist, ValidationError):
        return None, Response({"error": "Participant not found."}, status=status.HTTP_404_NOT_FOUND)


def _is_participant_call(request) -> bool:
    """Identify participant requests that should receive a 404 (ADR 0045).

    Read access to the named ZEV takes precedence. Accounts with read access
    elsewhere count as participants only for a current participation here.
    For accounts without community access, even a past participation counts.
    """
    from zev.services import own_participant_for_user

    user = request.user
    zev_id = request.query_params.get("zev_id")
    if zev_id and access.can_view(user, zev_id):
        return False
    if user.is_admin or access.viewable_zev_ids(user):
        return bool(zev_id) and own_participant_for_user(user, zev_id=zev_id) is not None
    return user.participations.exists()


def _participant_not_served() -> Response:
    return Response({"error": "Participant not found."}, status=status.HTTP_404_NOT_FOUND)


def _pdf_response(pdf_bytes: bytes, filename: str, *, disposition: str) -> HttpResponse:
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = content_disposition(disposition, filename)
    return response


class AnnualStatementView(APIView):
    """Download an annual statement PDF for a given ZEV, participant and year.

    Requires community read access. Participant requests return 404.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: OpenApiTypes.BINARY, 422: ApiErrorSerializer})
    def get(self, request, *args, **kwargs):
        year, error = _parse_year(request.query_params.get("year"))
        if error:
            return error

        if _is_participant_call(request):
            return _participant_not_served()
        participant_id = request.query_params.get("participant_id")
        zev_id = request.query_params.get("zev_id")
        if not participant_id or not zev_id:
            return Response(
                {"error": "participant_id and zev_id are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        zev, error = _get_authorised_zev(request, zev_id)
        if error:
            return error
        participant, error = _get_participant_in_zev(participant_id, zev)
        if error:
            return error

        try:
            statement = generate_annual_statement_pdf(participant, zev, year)
        except AllocationError as exc:
            return Response(analysis_error(exc), status=422)
        return _pdf_response(
            statement,
            f"annual-statement-{year}-{participant.party.sort_name}.pdf",
            disposition="inline",
        )


class FinancialSummaryView(APIView):
    """Download a producer’s annual financial summary for a ZEV.

    Requires community read access. Participant requests return 404.
    If the participant ID is omitted, try the caller’s record, then the
    participation of the issuer on 31 December of the requested year.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        year, error = _parse_year(request.query_params.get("year"))
        if error:
            return error

        if _is_participant_call(request):
            return _participant_not_served()
        zev_id = request.query_params.get("zev_id")
        if not zev_id:
            return Response({"error": "zev_id is required."}, status=status.HTTP_400_BAD_REQUEST)

        zev, error = _get_authorised_zev(request, zev_id)
        if error:
            return error

        participant_id = request.query_params.get("participant_id")
        if participant_id:
            participant, error = _get_participant_in_zev(participant_id, zev)
            if error:
                return error
        else:
            # Default to the caller's own record in this ZEV, then the
            # issuer's participation in it.
            participant = Participant.objects.filter(user=request.user, zev=zev).first()
            if not participant:
                issuer = issuer_on(zev, date(year, 12, 31))
                if issuer is not None:
                    participant = issuer.participations.order_by("-valid_from").first()
            if not participant:
                return Response(
                    {"error": "participant_id is required (no default participant found)."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        return _pdf_response(
            generate_financial_summary_pdf(zev, participant, year),
            f"financial-summary-{year}-{participant.party.sort_name}.pdf",
            disposition="attachment",
        )


class AnnualReportView(APIView):
    """Return energy balance, monthly trends and participant savings as JSON.

    Requires community read access, a ZEV ID and a calendar year.
    """

    permission_classes = [IsAuthenticated, HasZevAccess]

    @extend_schema(responses={200: OpenApiTypes.OBJECT, 422: ApiErrorSerializer})
    def get(self, request, *args, **kwargs):
        year, error = _parse_year(request.query_params.get("year"))
        if error:
            return error
        # year - 1 is read for the comparison line.
        if year == MINYEAR:
            return Response(
                {"error": f"year must be between {MINYEAR + 1} and {MAXYEAR - 1}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        zev_id = request.query_params.get("zev_id")
        if not zev_id:
            return Response({"error": "zev_id is required."}, status=status.HTTP_400_BAD_REQUEST)

        zev, error = _get_authorised_zev(request, zev_id)
        if error:
            return error

        try:
            return Response(build_annual_report(zev, year))
        except AllocationError as exc:
            return Response(analysis_error(exc), status=422)


class AncillaryCostsView(APIView):
    """Download billed costs for one community and inclusive reporting range."""

    permission_classes = [IsAuthenticated, HasZevAccess]

    def get(self, request, *args, **kwargs):
        params = request.query_params
        if not params.get("zev_id"):
            return Response({"error": "zev_id is required."}, status=400)
        if "year" in params:
            if "period_start" in params or "period_end" in params:
                return Response({"error": "Choose a year or a date range."}, status=400)
            year, error = _parse_year(params["year"])
            if error:
                return error
            start, end = date(year, 1, 1), date(year, 12, 31)
        else:
            start, end, error = parse_explicit_period(request)
            if error is not None:
                return error
            if start is None:
                return Response({"error": "Choose a year or a date range."}, status=400)
        if start.year < 1900:
            return Response({"error": "Choose a year between 1900 and 9998."}, status=400)
        zev, error = _get_authorised_zev(request, params["zev_id"])
        if error:
            return error
        response = HttpResponse(
            ancillary_workbook(zev, start, end),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = content_disposition(
            "attachment", f"ancillary-costs-{start}-{end}-{zev.pk}.xlsx",
        )
        response["Cache-Control"] = "private, no-store"
        return response


class TariffOverviewView(APIView):
    """Download a community’s tariffs as a PDF. Requires community read access.

    The default scope includes tariffs valid on the requested date (today
    if omitted). Use scope=all to include every tariff.
    """

    permission_classes = [IsAuthenticated, HasZevAccess]

    def get(self, request, *args, **kwargs):
        zev_id = request.query_params.get("zev_id")
        if not zev_id:
            return Response({"error": "zev_id is required."}, status=status.HTTP_400_BAD_REQUEST)

        zev, error = _get_authorised_zev(request, zev_id)
        if error:
            return error

        as_of, error = _parse_as_of(request.query_params.get("as_of"))
        if error:
            return error
        as_of = as_of or timezone.localdate()

        scope = request.query_params.get("scope", "valid")
        if scope not in ("valid", "all"):
            return Response(
                {"error": "scope must be 'valid' or 'all'."}, status=status.HTTP_400_BAD_REQUEST
            )

        return _pdf_response(
            generate_tariff_overview_pdf(zev, as_of, scope),
            f"tariff-overview-{as_of.isoformat()}.pdf",
            disposition="attachment",
        )
