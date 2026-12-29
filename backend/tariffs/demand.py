"""Operator evidence for an unrestricted monthly quarter-hour tariff (#529)."""

import calendar
import csv
import hashlib
import io
import re
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from django.utils import timezone as clock
from rest_framework import serializers

from allocation.validity import business_tz, period_window

from .errors import TariffValidationMixin, error_detail
from .models import BillingMode

CENT = Decimal("0.01")
QUARTER = timedelta(minutes=15)


def month_end(start):
    return start.replace(day=calendar.monthrange(start.year, start.month)[1])


def validate_month(tariff, month):
    if (
        tariff.billing_mode != BillingMode.DEMAND or month.day != 1
        or month < tariff.valid_from or tariff.valid_to and month_end(month) > tariff.valid_to
        or month_end(month) >= clock.localdate(timezone=business_tz())
    ):
        raise ValueError("demand_dates")


def _instant(value, start, end):
    try:
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None:
            raise ValueError
        instant = stamp.astimezone(timezone.utc)
        if not start <= instant < end or (instant - start) % QUARTER:
            raise ValueError
        if stamp.utcoffset() and stamp.utcoffset() != instant.astimezone(business_tz()).utcoffset():
            raise ValueError
        return instant
    except (ValueError, OverflowError):
        raise ValueError("demand_time") from None


def connection_peak(month: date, connection: str, data: str):
    """Read interval starts in increasing UTC order, including the repeated autumn hour."""
    start, end = period_window(month, month_end(month))
    expected = start
    maximum = Decimal("-1")
    peak = None
    substitutes = 0
    try:
        rows = csv.reader(io.StringIO(data.lstrip("\ufeff")), strict=True)
        if next(rows, []) != ["connection", "start", "kwh", "quality"]:
            raise ValueError("demand_csv")
        for row in rows:
            if (
                len(row) != 4 or row[0] != connection or row[3] not in ("measured", "substitute")
                or not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,5})?", row[2])
            ):
                raise ValueError("demand_csv")
            instant = _instant(row[1], start, end)
            if instant != expected:
                raise ValueError("demand_coverage")
            power = Decimal(row[2]) * 4
            if power > maximum:
                maximum, peak = power, instant
            substitutes += row[3] == "substitute"
            expected += QUARTER
    except csv.Error:
        raise ValueError("demand_csv") from None
    if expected != end:
        raise ValueError("demand_coverage")
    return maximum, peak, substitutes


class DemandRequestSerializer(TariffValidationMixin, serializers.Serializer):
    month = serializers.DateField()
    operation = serializers.ChoiceField(choices=["inspect", "preview", "confirm", "clear"])
    reference = serializers.CharField(max_length=80, required=False)
    connection = serializers.CharField(max_length=200, required=False)
    minimum_kw = serializers.DecimalField(max_digits=12, decimal_places=5, min_value=0, required=False)
    peak_kw = serializers.DecimalField(max_digits=12, decimal_places=5, min_value=0, required=False)
    peak_at = serializers.CharField(max_length=40, required=False)
    intervals = serializers.CharField(max_length=750000, required=False, trim_whitespace=False)
    net_chf = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0, required=False)
    digest = serializers.RegexField(r"^[a-f0-9]{64}$", required=False)
    previous_digest = serializers.RegexField(r"^[a-f0-9]{64}$", required=False)
    verified = serializers.BooleanField(required=False)

    def validate(self, attrs):
        op = attrs["operation"]
        invalid = bool(set(self.initial_data) - self.fields.keys())
        if op == "inspect":
            invalid |= set(attrs) != {"operation", "month"}
        elif op == "clear":
            invalid |= set(attrs) != {"operation", "month", "digest"}
        else:
            invalid |= not {"reference", "connection", "minimum_kw", "net_chf"} <= attrs.keys()
            invalid |= ("peak_kw" in attrs) == ("intervals" in attrs)
            invalid |= "intervals" in attrs and "peak_at" in attrs
            if op == "confirm":
                invalid |= self.initial_data.get("verified") is not True or "digest" not in attrs
            else:
                invalid |= bool({"verified", "digest", "previous_digest"} & attrs.keys())
        if invalid:
            raise serializers.ValidationError(error_detail("Check the monthly declaration.", "demand_terms"))
        return attrs


def demand_amount(peak, minimum, price):
    billable = max(peak, minimum)
    return billable, (billable * price).quantize(CENT, ROUND_HALF_UP)


def gross_amount(net, rate, inclusive):
    return (net * (1 + rate)).quantize(CENT, ROUND_HALF_UP) if inclusive else net


def statement(tariff, data):
    month = data["month"]
    validate_month(tariff, month)
    peak_at = None
    substitutes = 0
    intervals = data.get("intervals")
    if (expected := tariff.zev.grid_connection_point.strip()) and data["connection"] != expected:
        raise ValueError("demand_connection")
    if intervals:
        peak, peak_at, substitutes = connection_peak(month, data["connection"], intervals)
    else:
        peak = data["peak_kw"]
        if "peak_at" in data:
            peak_at = _instant(data["peak_at"], *period_window(month, month_end(month)))
    billable, amount = demand_amount(peak, data["minimum_kw"], tariff.price_chf_per_kw)
    if amount != data["net_chf"]:
        raise ValueError("demand_amount")
    return {
        "month": month.isoformat(), "connection": data["connection"], "reference": data["reference"],
        "source": "intervals" if intervals else "statement",
        "interval_digest": hashlib.sha256(intervals.encode()).hexdigest() if intervals else "",
        "substitutes": substitutes, "peak_at": peak_at.astimezone(business_tz()).isoformat() if peak_at else "",
        "peak_kw": str(peak), "minimum_kw": str(data["minimum_kw"]), "billable_kw": str(billable),
        "price_chf_per_kw": str(tariff.price_chf_per_kw), "net_chf": str(amount),
    }


class DemandShareSerializer(serializers.Serializer):
    participant = serializers.UUIDField()
    name = serializers.CharField()
    grid_kwh = serializers.CharField()
    amount_chf = serializers.CharField()
    embedded_vat = serializers.CharField()


class DemandConflictSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    invoice_number = serializers.CharField()
    status = serializers.CharField()


class DemandResultSerializer(serializers.Serializer):
    previous_digest = serializers.CharField(required=False)
    conflicts = DemandConflictSerializer(many=True, required=False)
    digest = serializers.CharField()
    confirmed = serializers.BooleanField()
    month = serializers.DateField()
    reference = serializers.CharField()
    connection = serializers.CharField()
    source = serializers.CharField()
    peak_at = serializers.CharField()
    substitutes = serializers.IntegerField()
    peak_kw = serializers.CharField()
    minimum_kw = serializers.CharField()
    billable_kw = serializers.CharField()
    price_chf_per_kw = serializers.CharField()
    net_chf = serializers.CharField()
    total_chf = serializers.CharField()
    vat_mode = serializers.CharField()
    vat_rate = serializers.CharField()
    grid_kwh = serializers.CharField()
    shares = DemandShareSerializer(many=True)
