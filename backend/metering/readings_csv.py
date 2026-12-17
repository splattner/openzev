"""One accepted reading per row, from the caller's scoped queryset."""

import csv
from io import StringIO
from itertools import batched

from allocation.validity import business_tz, period_window
from django.http import StreamingHttpResponse
from rest_framework import serializers
from rest_framework.negotiation import DefaultContentNegotiation
from rest_framework.utils.mediatypes import media_type_matches


# Ten full years of readings fit in one download, including leap days.
MAX_EXPORT_DAYS = 3660


class ReadingsCsvNegotiation(DefaultContentNegotiation):
    """The action streams CSV itself. DRF only renders errors, as JSON."""

    def get_accept_list(self, request):
        accepted = super().get_accept_list(request)
        if any(media_type_matches("text/csv", media_type) for media_type in accepted):
            return ["application/json"]
        return accepted


class ReadingsCsvParams(serializers.Serializer):
    metering_point = serializers.UUIDField()
    date_from = serializers.DateField()
    date_to = serializers.DateField()

    def validate(self, attrs):
        if attrs["date_from"] > attrs["date_to"]:
            raise serializers.ValidationError({"date_to": "Must be on or after date_from."})
        if (attrs["date_to"] - attrs["date_from"]).days + 1 > MAX_EXPORT_DAYS:
            raise serializers.ValidationError({"date_to": f"Select at most {MAX_EXPORT_DAYS} days."})
        try:
            attrs["window"] = period_window(attrs["date_from"], attrs["date_to"])
        except OverflowError:
            raise serializers.ValidationError("Date range outside supported bounds.") from None
        return attrs


_COLUMNS = ("timestamp", "direction", "energy_kwh", "resolution", "import_source", "condition")


def _safe_code(value):
    # Transfer archives can supply unexpected codes. Keep numeric kWh untouched.
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")) else value


def _csv_chunks(readings):
    rows = readings.order_by("timestamp", "direction").values_list(*_COLUMNS)
    tz = business_tz()
    yield ",".join(_COLUMNS) + "\n"
    # Group rows into response chunks to avoid one HTTP write per reading.
    for batch in batched(rows.iterator(), 1000):
        buffer = StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        for timestamp, direction, kwh, resolution, source, condition in batch:
            writer.writerow((
                timestamp.astimezone(tz).isoformat(), _safe_code(direction), kwh,
                _safe_code(resolution), _safe_code(source), _safe_code(condition),
            ))
        yield buffer.getvalue()


def readings_csv_response(queryset, params):
    query = ReadingsCsvParams(data=params)
    query.is_valid(raise_exception=True)
    start, end = query.validated_data["window"]
    readings = queryset.filter(
        metering_point_id=query.validated_data["metering_point"], timestamp__gte=start, timestamp__lt=end,
    )
    return StreamingHttpResponse(
        _csv_chunks(readings),
        content_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="readings.csv"', "Cache-Control": "private, no-store"},
    )
