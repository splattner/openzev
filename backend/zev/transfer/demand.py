"""Validate historical shares without trusting a live declaration or remapped IDs."""

import re
from datetime import date
from decimal import Decimal

from invoices.demand import existing_items, same_monthly_charge
from invoices.models import InvoiceItem, InvoiceStatus
from tariffs.demand import demand_amount, gross_amount, month_end
from tariffs.models import TariffCategory
from zev.models import VatMode


def _rounded_share(amount, total, weight, denominator):
    # A partial archive cannot determine which tied participant received the last cent.
    cents = amount * 100
    if cents != int(cents) or not denominator:
        return amount == total == 0
    whole, remainder = divmod(int(total * 100) * int(weight * 10**8), int(denominator * 10**8))
    return cents == whole or bool(remainder and cents == whole + 1)


def validate_restored_items(invoice, items):
    """Only accept historical evidence. Restored data never authorizes generation."""
    seen = set()
    for item in items:
        evidence = item.demand_evidence
        if item.item_type != InvoiceItem.ItemType.DEMAND:
            if evidence is not None:
                raise ValueError("Unexpected demand evidence.")
            continue
        if not isinstance(evidence, dict):
            raise ValueError("Missing demand evidence.")

        def number(field):
            value = evidence.get(field)
            if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,8})?", value):
                raise ValueError("Invalid demand amount.")
            return Decimal(value)

        if not isinstance(evidence.get("month"), str):
            raise ValueError("Invalid demand month.")
        month = date.fromisoformat(evidence["month"])
        price = number("price_chf_per_kw")
        billable, net = demand_amount(number("peak_kw"), number("minimum_kw"), price)
        rate = number("vat_rate")
        if billable >= 10**7 or not 0 < price < 10**5 or rate > 1:
            raise ValueError("Invalid demand measurement or rate.")
        inclusive = evidence.get("vat_mode") == VatMode.INCLUSIVE
        registered = evidence.get("vat_mode") == VatMode.REGISTERED
        gross = gross_amount(net, rate, inclusive)
        embedded = number("embedded_vat")
        weight, total_weight = number("participant_kwh"), number("grid_kwh")
        if (
            month.day != 1 or evidence.get("month") != month.isoformat()
            or invoice.period_start > month or invoice.period_end < month_end(month)
            or month in seen or item.tariff_category != TariffCategory.GRID_FEES
            or item.unit != "flat" or item.quantity_kwh != 1 or item.total_chf != item.unit_price_chf
            or number("billable_kw") != billable
            or net != number("net_chf") or gross != number("total_chf")
            or not embedded <= item.total_chf <= gross
            or not 0 < weight <= total_weight
            or not _rounded_share(item.total_chf, gross, weight, total_weight)
            or not _rounded_share(embedded, gross - net, item.total_chf, gross)
            or (evidence.get("vat_mode") == VatMode.NOT_REGISTERED and rate)
            or registered != (invoice.vat_base_chf is not None)
            or inclusive != (invoice.embedded_vat_chf is not None)
            or invoice.vat_rate != (rate if registered else 0)
            or not re.fullmatch("[a-f0-9]{64}", str(evidence.get("digest", "")))
            or evidence.get("source") not in ("statement", "intervals")
            or evidence.get("vat_mode") not in VatMode.values
            or not all(isinstance(evidence.get(k), str) and evidence[k] for k in ("connection", "reference", "digest"))
        ):
            raise ValueError("Inconsistent monthly demand evidence.")
        seen.add(month)
        if invoice.status == InvoiceStatus.CANCELLED:
            continue
        previous = existing_items(invoice.zev, month)
        if previous.filter(invoice__participant_id=invoice.participant_id).exists():
            raise ValueError("Duplicate demand share for the same participant and month.")
        # A correction can leave drafts from different confirmations in one archive.
        # Only issued shares must already reconcile, regardless of import order.
        if invoice.status == InvoiceStatus.DRAFT:
            continue
        amount = item.total_chf
        issued = previous.exclude(invoice__status=InvoiceStatus.DRAFT)
        for prior_amount, other in issued.values_list("total_chf", "demand_evidence"):
            amount += prior_amount
            weight += Decimal(other["participant_kwh"])
            embedded += Decimal(other["embedded_vat"])
            if (
                not same_monthly_charge(other, evidence)
                or weight > total_weight or amount > gross or embedded > gross - net
                or (weight == total_weight and (amount != gross or embedded != gross - net))
            ):
                raise ValueError("Conflicting demand charges for the same month.")
