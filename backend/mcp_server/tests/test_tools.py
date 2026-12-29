"""Per-tool coverage (SPEC-2026-mcp-server §6, §10)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from decimal import Decimal

import pytest
from django.core.cache import cache
from accounts.throttling import AuditListThrottle
from audit.models import AuditEvent
from rest_framework.pagination import PageNumberPagination
from rest_framework.test import APIClient
from testing.helpers import authenticate

from invoices.models import Credit, CreditApplication, InvoiceStatus
from metering.models import ImportLog, ImportSource, MeterReading, ReadingDirection, ReadingResolution
from testing.factories import (
    InvoiceFactory,
    InvoiceItemFactory,
    MeteringPointAssignmentFactory,
    MeteringPointFactory,
    ParticipantFactory,
    ZevFactory,
)

from .conftest import call_tool

pytestmark = pytest.mark.django_db


def _tool_result(response):
    body = response.json()
    assert "error" not in body, body
    return body["result"]


def _structured(response):
    return _tool_result(response)["structuredContent"]


def _is_error(response) -> bool:
    return _tool_result(response)["isError"]


class TestListZevs:
    def test_owner_sees_only_their_own_zevs(self, owner_mcp_client, owner_user):
        mine = ZevFactory(owner=owner_user)
        ZevFactory()  # somebody else's

        result = _structured(call_tool(owner_mcp_client, "list_zevs"))
        ids = {z["id"] for z in result["zevs"]}
        assert ids == {str(mine.id)}
        row = result["zevs"][0]
        assert set(row) == {"id", "name", "billing_interval", "start_date", "is_disabled"}

    def test_admin_sees_every_zev(self, admin_mcp_client):
        z1, z2 = ZevFactory(), ZevFactory()
        result = _structured(call_tool(admin_mcp_client, "list_zevs"))
        ids = {z["id"] for z in result["zevs"]}
        assert {str(z1.id), str(z2.id)} <= ids


class TestListParticipants:
    def test_lists_participants_with_assignments_and_no_contact_details(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        anna = ParticipantFactory(
            zev=zev, first_name="Anna", last_name="Muster",
            email="anna@example.com", phone="+41 79 000 00 00",
            valid_from=date(2025, 1, 1),
        )
        meter = MeteringPointFactory(zev=zev, meter_id="CH-MCP-0001")
        MeteringPointAssignmentFactory(metering_point=meter, participant=anna, valid_from=date(2025, 1, 1))

        result = _structured(call_tool(owner_mcp_client, "list_participants", {"zev_id": str(zev.id)}))

        assert len(result["participants"]) == 1
        row = result["participants"][0]
        assert row["id"] == str(anna.id)
        assert row["full_name"] == "Anna Muster"
        assert row["metering_points"] == [
            {"meter_id": "CH-MCP-0001", "meter_type": meter.meter_type, "valid_from": "2025-01-01", "valid_to": None}
        ]
        assert set(row) == {
            "id", "full_name", "valid_from", "valid_to", "has_account", "onboarding_status", "metering_points",
        }
        assert "anna@example.com" not in str(result)

    def test_query_filters_by_name(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        ParticipantFactory(zev=zev, first_name="Anna", last_name="Muster", valid_from=date(2025, 1, 1))
        ParticipantFactory(zev=zev, first_name="Ben", last_name="Baumann", valid_from=date(2025, 1, 1))

        result = _structured(
            call_tool(owner_mcp_client, "list_participants", {"zev_id": str(zev.id), "query": "baum"})
        )
        assert [p["full_name"] for p in result["participants"]] == ["Ben Baumann"]

    def test_active_on_hides_former_participants_unless_include_inactive(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        ParticipantFactory(zev=zev, first_name="Old", last_name="Tenant",
                           valid_from=date(2024, 1, 1), valid_to=date(2025, 10, 31))
        ParticipantFactory(zev=zev, first_name="New", last_name="Tenant", valid_from=date(2025, 11, 1))
        args = {"zev_id": str(zev.id), "active_on": "2025-12-01"}

        result = _structured(call_tool(owner_mcp_client, "list_participants", args))
        assert [p["full_name"] for p in result["participants"]] == ["New Tenant"]
        assert result["active_on"] == "2025-12-01"

        result = _structured(
            call_tool(owner_mcp_client, "list_participants", {**args, "include_inactive": True})
        )
        assert {p["full_name"] for p in result["participants"]} == {"Old Tenant", "New Tenant"}

    def test_limit_caps_and_reports_truncation(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        for i in range(3):
            ParticipantFactory(zev=zev, last_name=f"P{i}", valid_from=date(2025, 1, 1))

        result = _structured(
            call_tool(owner_mcp_client, "list_participants", {"zev_id": str(zev.id), "limit": 2.0})
        )
        assert len(result["participants"]) == 2
        assert result["truncated"] is True
        assert result["total"] == 3

    def test_owner_cannot_list_another_owners_participants(self, zev, owner_mcp_client):
        other_zev = ZevFactory()
        ParticipantFactory(zev=other_zev, first_name="Secret", last_name="Person", valid_from=date(2025, 1, 1))

        response = call_tool(owner_mcp_client, "list_participants", {"zev_id": str(other_zev.id)})
        assert _is_error(response)
        assert "Secret" not in str(response.json())


class TestPeriodReadiness:
    def test_invalid_arguments_missing_zev_id(self, zev, owner_mcp_client):
        response = call_tool(owner_mcp_client, "period_readiness", {})
        assert response.json()["error"]["code"] == -32602

    def test_owner_cannot_see_another_owners_zev(self, zev, owner_mcp_client):
        other_zev = ZevFactory()
        response = call_tool(owner_mcp_client, "period_readiness", {"zev_id": str(other_zev.id)})
        result = _tool_result(response)
        assert result["isError"] is True
        assert "Permission denied" in result["content"][0]["text"]

    def test_zev_with_no_master_data_returns_setup_form(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user, start_date=date(2026, 1, 1))
        result = _structured(call_tool(owner_mcp_client, "period_readiness", {"zev_id": str(zev.id)}))
        assert result["zev_id"] == str(zev.id)
        assert result["period"] is None
        assert "setup" in result
        assert all("link" not in str(k) for k in result["setup"])

    def test_admin_can_read_any_owners_zev(self, admin_mcp_client):
        zev = ZevFactory()
        result = _structured(call_tool(admin_mcp_client, "period_readiness", {"zev_id": str(zev.id)}))
        assert result["zev_id"] == str(zev.id)


class TestFindInvoices:
    def test_owner_finds_their_own_invoices(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        participant = ParticipantFactory(zev=zev, first_name="Anna", last_name="Muster")
        InvoiceFactory(
            zev=zev, participant=participant,
            period_start=date(2026, 1, 1), period_end=date(2026, 1, 31),
            status=InvoiceStatus.DRAFT, total_chf=Decimal("42.00"),
        )

        result = _structured(call_tool(owner_mcp_client, "find_invoices", {"zev_id": str(zev.id)}))
        assert len(result["invoices"]) == 1
        row = result["invoices"][0]
        assert row["participant_name"] == "Anna Muster"
        assert row["total_chf"] == "42.00"

    def test_rows_carry_the_amount_due_after_credit_and_payments(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        participant = ParticipantFactory(zev=zev)
        InvoiceFactory(
            zev=zev, participant=participant, status=InvoiceStatus.SENT,
            total_chf=Decimal("100.00"), credit_applied_chf=Decimal("30.00"),
        )

        result = _structured(call_tool(owner_mcp_client, "find_invoices", {"zev_id": str(zev.id)}))
        row = result["invoices"][0]
        assert (row["total_chf"], row["credit_applied_chf"], row["amount_due_chf"], row["paid_chf"]) == (
            "100.00", "30.00", "70.00", "0.00",
        )

    def test_participant_query_filters_by_name(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        anna = ParticipantFactory(zev=zev, first_name="Anna", last_name="Muster")
        ben = ParticipantFactory(zev=zev, first_name="Ben", last_name="Baumann")
        InvoiceFactory(zev=zev, participant=anna, period_start=date(2026, 1, 1), period_end=date(2026, 1, 31))
        InvoiceFactory(zev=zev, participant=ben, period_start=date(2026, 1, 1), period_end=date(2026, 1, 31))

        result = _structured(
            call_tool(owner_mcp_client, "find_invoices", {"zev_id": str(zev.id), "participant_query": "anna"})
        )
        assert len(result["invoices"]) == 1
        assert result["invoices"][0]["participant_name"] == "Anna Muster"
        assert "truncated" not in result

    def test_name_match_beyond_page_cap_is_not_reported_as_absent(self, owner_mcp_client, owner_user, monkeypatch):
        monkeypatch.setattr(PageNumberPagination, "page_size", 1)
        zev = ZevFactory(owner=owner_user)
        anna = ParticipantFactory(zev=zev, first_name="Anna", last_name="Muster")
        ben = ParticipantFactory(zev=zev, first_name="Ben", last_name="Baumann")
        for month in range(1, 12):
            InvoiceFactory(
                zev=zev, participant=anna if month == 1 else ben,
                period_start=date(2026, month, 1), period_end=date(2026, month, 28),
            )

        args = {"zev_id": str(zev.id), "participant_query": "Anna"}
        result = _structured(call_tool(owner_mcp_client, "find_invoices", args))
        assert result["invoices"] == []
        assert result["truncated"] is True
        assert "total" not in result
        assert "newest 10 invoices" in result["note"]
        assert AuditEvent.objects.get(action_type="mcp.tool.call").metadata_json["subrequests"] == 10

        args["period_end"] = "2026-01-31"
        complete = _structured(call_tool(owner_mcp_client, "find_invoices", args))
        assert [row["participant_id"] for row in complete["invoices"]] == [str(anna.id)]
        assert "truncated" not in complete

    def test_participant_id_narrows_server_side(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        anna = ParticipantFactory(zev=zev, first_name="Anna", last_name="Muster")
        ben = ParticipantFactory(zev=zev, first_name="Ben", last_name="Baumann")
        InvoiceFactory(zev=zev, participant=anna, period_start=date(2026, 1, 1), period_end=date(2026, 1, 31))
        InvoiceFactory(zev=zev, participant=ben, period_start=date(2026, 1, 1), period_end=date(2026, 1, 31))

        result = _structured(
            call_tool(owner_mcp_client, "find_invoices", {"zev_id": str(zev.id), "participant_id": str(ben.id)})
        )
        assert [r["participant_id"] for r in result["invoices"]] == [str(ben.id)]

    def test_limit_caps_and_reports_truncation(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        participant = ParticipantFactory(zev=zev)
        for i in range(5):
            InvoiceFactory(
                zev=zev, participant=participant, invoice_number=f"INV-{i:03d}",
                period_start=date(2026, i + 1, 1), period_end=date(2026, i + 1, 28),
            )

        result = _structured(
            call_tool(owner_mcp_client, "find_invoices", {"zev_id": str(zev.id), "limit": 2.0})
        )
        assert len(result["invoices"]) == 2
        assert result["truncated"] is True
        assert result["total"] == 5

        args = {"zev_id": str(zev.id), "participant_query": "  ", "limit": 2.0}
        assert _structured(call_tool(owner_mcp_client, "find_invoices", args)) == result

        InvoiceFactory(zev=zev, participant=ParticipantFactory(zev=zev, last_name="Other"))
        args["participant_query"] = participant.last_name
        filtered = _structured(call_tool(owner_mcp_client, "find_invoices", args))
        assert len(filtered["invoices"]) == 2
        assert filtered["truncated"] is True
        assert filtered["total"] == 5
        args["limit"] = 2.5
        assert call_tool(owner_mcp_client, "find_invoices", args).json()["error"]["code"] == -32602


class TestInvoicesWithPdf:
    """An invoice with a generated PDF makes ``InvoiceSerializer`` build an
    absolute URL, which needs the outer request's ``HTTP_HOST`` — behind a
    proxy ``SERVER_NAME`` is the WSGI server's name and not an allowed host."""

    @staticmethod
    def _proxied(client):
        # ``testserver`` is allowed in the test settings; ``wsgi-internal`` is not.
        client.defaults.update(SERVER_NAME="wsgi-internal", HTTP_HOST="testserver")
        return client

    def test_find_invoices_succeeds_with_a_pdf(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        InvoiceFactory(zev=zev, participant=ParticipantFactory(zev=zev), pdf_file="invoices/a.pdf")

        response = call_tool(self._proxied(owner_mcp_client), "find_invoices", {"zev_id": str(zev.id)})

        assert not _is_error(response)
        assert len(_structured(response)["invoices"]) == 1

    def test_explain_invoice_succeeds_with_a_pdf(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        invoice = InvoiceFactory(zev=zev, participant=ParticipantFactory(zev=zev), pdf_file="invoices/a.pdf")

        response = call_tool(self._proxied(owner_mcp_client), "explain_invoice", {"invoice_id": str(invoice.id)})

        assert not _is_error(response)
        assert _structured(response)["invoice"]["id"] == str(invoice.id)


class TestExplainInvoice:
    def test_breaks_down_lines_and_by_type(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        participant = ParticipantFactory(zev=zev)
        invoice = InvoiceFactory(
            zev=zev, participant=participant,
            period_start=date(2026, 2, 1), period_end=date(2026, 2, 28),
            total_local_kwh=Decimal("80.0000"), total_grid_kwh=Decimal("20.0000"),
            total_chf=Decimal("30.00"),
        )
        InvoiceItemFactory(
            invoice=invoice, item_type="local_energy", quantity_kwh=Decimal("80.0000"),
            unit_price_chf=Decimal("0.20000"), total_chf=Decimal("16.00"),
        )
        InvoiceItemFactory(
            invoice=invoice, item_type="grid_energy", quantity_kwh=Decimal("20.0000"),
            unit_price_chf=Decimal("0.70000"), total_chf=Decimal("14.00"),
        )

        result = _structured(call_tool(owner_mcp_client, "explain_invoice", {"invoice_id": str(invoice.id)}))
        assert len(result["lines"]) == 2
        assert result["by_type"]["local_energy"]["amount_chf"] == "16.00"
        assert result["energy"]["local_kwh"] == 80.0
        assert result["energy"]["grid_kwh"] == 20.0
        assert result["energy"]["local_share_pct"] == 80.0
        assert result["previous"] is None
        assert result["change"] is None

    def test_by_type_kwh_comes_from_invoice_totals_not_line_sums(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        invoice = InvoiceFactory(
            zev=zev, participant=ParticipantFactory(zev=zev),
            period_start=date(2026, 2, 1), period_end=date(2026, 2, 28),
            total_local_kwh=Decimal("300.0000"), total_grid_kwh=Decimal("1000.0000"),
        )
        # Energy, grid use and levies bill the same 1,000 kWh on separate lines.
        for description in ("Energy", "Grid use", "Levy A", "Levy B", "Levy C"):
            InvoiceItemFactory(
                invoice=invoice, item_type="grid_energy", description=description,
                quantity_kwh=Decimal("1000.0000"), total_chf=Decimal("10.00"),
            )
        InvoiceItemFactory(
            invoice=invoice, item_type="local_energy", quantity_kwh=Decimal("300.0000"), total_chf=Decimal("60.00"),
        )
        for description in ("Meter fee", "Admin fee", "Base fee"):
            InvoiceItemFactory(
                invoice=invoice, item_type="fee", description=description, unit="month",
                quantity_kwh=Decimal("3.0000"), total_chf=Decimal("2.00"),
            )

        result = _structured(call_tool(owner_mcp_client, "explain_invoice", {"invoice_id": str(invoice.id)}))
        assert result["by_type"]["grid_energy"] == {"kwh": 1000.0, "amount_chf": "50.00"}
        assert result["by_type"]["local_energy"] == {"kwh": 300.0, "amount_chf": "60.00"}
        assert result["by_type"]["fee"] == {"amount_chf": "6.00"}
        assert result["by_type"]["grid_energy"]["kwh"] == result["energy"]["grid_kwh"]
        assert result["by_type"]["local_energy"]["kwh"] == result["energy"]["local_kwh"]

    def test_fee_lines_carry_their_unit_and_no_kwh_quantity(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        invoice = InvoiceFactory(zev=zev, participant=ParticipantFactory(zev=zev))
        InvoiceItemFactory(invoice=invoice, item_type="local_energy", quantity_kwh=Decimal("80.0000"))
        InvoiceItemFactory(
            invoice=invoice, item_type="fee", description="Meter fee", unit="month",
            quantity_kwh=Decimal("3.0000"), total_chf=Decimal("6.00"),
        )

        lines = {
            line["type"]: line
            for line in _structured(call_tool(owner_mcp_client, "explain_invoice", {"invoice_id": str(invoice.id)}))["lines"]
        }
        assert (lines["local_energy"]["quantity"], lines["local_energy"]["unit"]) == (80.0, "kWh")
        assert lines["local_energy"]["quantity_kwh"] == 80.0
        assert (lines["fee"]["quantity"], lines["fee"]["unit"]) == (3.0, "month")
        assert "quantity_kwh" not in lines["fee"]

    def test_producer_invoice_counts_feed_in_once_and_keeps_local_sale_apart(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        invoice = InvoiceFactory(
            zev=zev, participant=ParticipantFactory(zev=zev),
            period_start=date(2026, 2, 1), period_end=date(2026, 2, 28),
            total_local_kwh=Decimal("50.0000"), total_local_sold_kwh=Decimal("200.0000"),
            total_grid_kwh=Decimal("0.0000"), total_feed_in_kwh=Decimal("4000.0000"),
        )
        # Feed-in and HKN are two lines over the same 4,000 kWh.
        InvoiceItemFactory(
            invoice=invoice, item_type="feed_in", description="Feed-in",
            quantity_kwh=Decimal("4000.0000"), total_chf=Decimal("-200.00"),
        )
        InvoiceItemFactory(
            invoice=invoice, item_type="feed_in", description="HKN",
            quantity_kwh=Decimal("4000.0000"), total_chf=Decimal("-40.00"),
        )
        # A purchase and a credit for the local sale land on the same type.
        InvoiceItemFactory(
            invoice=invoice, item_type="local_energy", description="Local purchase",
            quantity_kwh=Decimal("50.0000"), total_chf=Decimal("10.00"),
        )
        InvoiceItemFactory(
            invoice=invoice, item_type="local_energy", description="Local sale",
            quantity_kwh=Decimal("200.0000"), total_chf=Decimal("-40.00"),
        )

        by_type = _structured(
            call_tool(owner_mcp_client, "explain_invoice", {"invoice_id": str(invoice.id)})
        )["by_type"]
        assert by_type["feed_in"] == {"kwh": 4000.0, "amount_chf": "-240.00"}
        assert by_type["local_energy"] == {"kwh": 50.0, "sold_kwh": 200.0, "amount_chf": "-30.00"}

    def test_change_by_type_kwh_delta_uses_totals_and_skips_fees(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        participant = ParticipantFactory(zev=zev)
        previous = InvoiceFactory(
            zev=zev, participant=participant, status=InvoiceStatus.SENT,
            period_start=date(2026, 1, 1), period_end=date(2026, 1, 31),
            total_grid_kwh=Decimal("800.0000"),
        )
        current = InvoiceFactory(
            zev=zev, participant=participant,
            period_start=date(2026, 2, 1), period_end=date(2026, 2, 28),
            total_grid_kwh=Decimal("1000.0000"),
        )
        for invoice, fee in ((previous, "4.00"), (current, "6.00")):
            for description in ("Energy", "Grid use", "Levy"):
                InvoiceItemFactory(
                    invoice=invoice, item_type="grid_energy", description=description,
                    quantity_kwh=invoice.total_grid_kwh, total_chf=Decimal("10.00"),
                )
            InvoiceItemFactory(
                invoice=invoice, item_type="fee", unit="month", quantity_kwh=Decimal("1.0000"), total_chf=Decimal(fee),
            )

        change = _structured(
            call_tool(owner_mcp_client, "explain_invoice", {"invoice_id": str(current.id)})
        )["change"]["by_type"]
        assert change["grid_energy"] == {"kwh_delta": 200.0, "amount_delta_chf": "0.00"}
        assert change["fee"] == {"amount_delta_chf": "2.00"}

    def test_names_the_credit_applied_and_the_credit_notes_issued(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        participant = ParticipantFactory(zev=zev)
        source = InvoiceFactory(zev=zev, participant=participant, period_start=date(2026, 1, 1), period_end=date(2026, 1, 31))
        credit = Credit.objects.create(
            zev=zev, participant=participant, source_invoice=source, credit_number="CN-00001", kind="adjustment",
            reason="Overcharged", amount_chf=Decimal("50.00"), vat_mode="not_registered",
        )
        current = InvoiceFactory(
            zev=zev, participant=participant, period_start=date(2026, 2, 1), period_end=date(2026, 2, 28),
            total_chf=Decimal("80.00"), credit_applied_chf=Decimal("50.00"),
        )
        CreditApplication.objects.create(credit=credit, invoice=current, amount_chf=Decimal("50.00"))

        used = _structured(call_tool(owner_mcp_client, "explain_invoice", {"invoice_id": str(current.id)}))["invoice"]
        assert (used["total_chf"], used["credit_applied_chf"], used["amount_due_chf"]) == ("80.00", "50.00", "30.00")
        assert used["credits_applied"] == [{"credit_number": "CN-00001", "amount_chf": "50.00", "released": False}]
        issued = _structured(call_tool(owner_mcp_client, "explain_invoice", {"invoice_id": str(source.id)}))["invoice"]
        assert [(c["credit_number"], c["amount_chf"], c["remaining_chf"], c["status"]) for c in issued["credits_issued"]] == [
            ("CN-00001", "50.00", "0.00", "used"),
        ]

    def test_finds_previous_invoice_and_skips_cancelled(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        participant = ParticipantFactory(zev=zev)
        older_cancelled = InvoiceFactory(
            zev=zev, participant=participant,
            period_start=date(2025, 11, 1), period_end=date(2025, 11, 30),
            status=InvoiceStatus.CANCELLED, total_chf=Decimal("999.00"),
        )
        actual_previous = InvoiceFactory(
            zev=zev, participant=participant,
            period_start=date(2025, 12, 1), period_end=date(2025, 12, 31),
            status=InvoiceStatus.SENT, total_chf=Decimal("50.00"),
        )
        current = InvoiceFactory(
            zev=zev, participant=participant,
            period_start=date(2026, 1, 1), period_end=date(2026, 1, 31),
            status=InvoiceStatus.DRAFT, total_chf=Decimal("60.00"),
        )

        result = _structured(call_tool(owner_mcp_client, "explain_invoice", {"invoice_id": str(current.id)}))
        assert result["previous"] is not None
        assert result["previous"]["id"] == str(actual_previous.id)
        assert result["previous"]["id"] != str(older_cancelled.id)
        assert result["change"]["total_chf"] == "10.00"

    def test_compare_previous_false_skips_lookup(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        participant = ParticipantFactory(zev=zev)
        InvoiceFactory(
            zev=zev, participant=participant,
            period_start=date(2025, 12, 1), period_end=date(2025, 12, 31),
        )
        current = InvoiceFactory(
            zev=zev, participant=participant,
            period_start=date(2026, 1, 1), period_end=date(2026, 1, 31),
        )
        result = _structured(
            call_tool(owner_mcp_client, "explain_invoice", {"invoice_id": str(current.id), "compare_previous": False})
        )
        assert result["previous"] is None

    def test_owner_cannot_read_another_owners_invoice(self, zev, owner_mcp_client):
        other_zev = ZevFactory()
        other_participant = ParticipantFactory(zev=other_zev)
        other_invoice = InvoiceFactory(zev=other_zev, participant=other_participant)

        response = call_tool(owner_mcp_client, "explain_invoice", {"invoice_id": str(other_invoice.id)})
        assert _is_error(response) is True


class TestImportTriage:
    @pytest.mark.parametrize("visible_problems", [0, 2])
    def test_partial_scan_never_claims_complete_problem_counts(
        self, owner_mcp_client, owner_user, monkeypatch, visible_problems,
    ):
        monkeypatch.setattr(PageNumberPagination, "page_size", 1)
        zev = ZevFactory(owner=owner_user)
        older = ImportLog.objects.create(zev=zev, source=ImportSource.CSV, errors=["older error"])
        ImportLog.objects.filter(pk=older.pk).update(created_at=datetime.now(timezone.utc) - timedelta(days=1))
        other = ZevFactory(owner=owner_user)
        for index in range(5):
            ImportLog.objects.create(
                zev=zev if index < visible_problems else other, source=ImportSource.CSV, warnings=["check"],
            )

        args = {"zev_id": str(zev.id).upper(), "limit": 1}
        result = _structured(call_tool(owner_mcp_client, "import_triage", args))
        assert len(result["imports"]) == min(visible_problems, 1)
        assert result["truncated"] is True
        assert "totals" not in result
        assert result["partial_totals"] == {
            "imports": visible_problems, "with_errors": 0, "with_warnings": visible_problems, "rows_skipped": 0,
        }
        assert "newest 5 imports across all communities you can access" in result["note"]
        assert AuditEvent.objects.get(action_type="mcp.tool.call").metadata_json["subrequests"] == 5

    def test_cutoff_day_is_inclusive_and_older_pages_do_not_make_totals_partial(
        self, owner_mcp_client, owner_user, monkeypatch,
    ):
        monkeypatch.setattr(PageNumberPagination, "page_size", 1)
        zev = ZevFactory(owner=owner_user)
        for day in range(1, 7):
            log = ImportLog.objects.create(zev=zev, source=ImportSource.CSV, errors=["problem"])
            ImportLog.objects.filter(pk=log.pk).update(created_at=datetime(2026, 1, day, 12, tzinfo=timezone.utc))

        args = {"since": "2026-01-02", "limit": 2.0}
        partial = _structured(call_tool(owner_mcp_client, "import_triage", args))
        assert partial["partial_totals"]["imports"] == 5
        args["since"] = "2026-01-03"
        complete = _structured(call_tool(owner_mcp_client, "import_triage", args))
        assert complete["totals"]["imports"] == 4
        assert complete["truncated"] is True  # output limit only
        assert "note" not in complete
        args["since"] = "2026-01-06"
        single = _structured(call_tool(owner_mcp_client, "import_triage", args))
        assert single["totals"]["imports"] == 1
        assert "truncated" not in single
        args["limit"] = 2.5
        assert call_tool(owner_mcp_client, "import_triage", args).json()["error"]["code"] == -32602

    def test_summarises_errors_and_extracts_meter_ids(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        ImportLog.objects.create(
            zev=zev, source=ImportSource.CSV, filename="demo.csv",
            rows_total=10, rows_imported=9, rows_skipped=1,
            errors=["Row 4: meter CH-DEMO-CONS-0009 not found in this ZEV (skipped)."],
            warnings=[],
        )
        ImportLog.objects.create(
            zev=zev, source=ImportSource.CSV, filename="clean.csv",
            rows_total=5, rows_imported=5, rows_skipped=0, errors=[], warnings=[],
        )

        result = _structured(call_tool(owner_mcp_client, "import_triage", {"zev_id": str(zev.id)}))
        assert len(result["imports"]) == 1  # only_problems defaults True
        row = result["imports"][0]
        assert row["error_count"] == 1
        assert "CH-DEMO-CONS-0009" in row["metering_points"]
        assert result["totals"]["imports"] == 1

    def test_only_problems_false_includes_clean_imports(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        ImportLog.objects.create(
            zev=zev, source=ImportSource.CSV, filename="clean.csv",
            rows_total=5, rows_imported=5, rows_skipped=0, errors=[], warnings=[],
        )
        result = _structured(
            call_tool(owner_mcp_client, "import_triage", {"zev_id": str(zev.id), "only_problems": False})
        )
        assert len(result["imports"]) == 1

    def test_limit_caps_and_reports_truncation(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        for i in range(3):
            ImportLog.objects.create(
                zev=zev, source=ImportSource.CSV, filename=f"f{i}.csv",
                rows_total=1, rows_imported=0, rows_skipped=1,
                errors=[f"boom {i}"], warnings=[],
            )
        result = _structured(
            call_tool(owner_mcp_client, "import_triage", {"zev_id": str(zev.id), "limit": 2.0})
        )
        assert len(result["imports"]) == 2
        assert result["truncated"] is True
        assert result["totals"] == {"imports": 3, "with_errors": 3, "with_warnings": 0, "rows_skipped": 3}
        assert "partial_totals" not in result


class TestConsumptionSummary:
    def test_span_over_400_days_is_rejected(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        response = call_tool(owner_mcp_client, "consumption_summary", {
            "zev_id": str(zev.id), "date_from": "2025-01-01", "date_to": "2026-06-01",
        })
        assert _is_error(response) is True

    def test_happy_path_shape_with_no_readings(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        result = _structured(call_tool(owner_mcp_client, "consumption_summary", {
            "zev_id": str(zev.id), "date_from": "2026-01-01", "date_to": "2026-01-31", "bucket": "day",
        }))
        assert result["totals"]["consumed_kwh"] == 0.0
        assert result["totals"]["self_consumption_pct"] is None
        assert result["series"] == []

    @staticmethod
    def _consumer(zev, name, kwh, ts=datetime(2026, 1, 10, 18, 0, tzinfo=timezone.utc)):
        participant = ParticipantFactory(zev=zev, first_name=name, last_name="Test", valid_from=date(2026, 1, 1))
        meter = MeteringPointFactory(zev=zev, meter_type="consumption")
        MeteringPointAssignmentFactory(metering_point=meter, participant=participant, valid_from=date(2026, 1, 1))
        MeterReading.objects.create(
            metering_point=meter, timestamp=ts, energy_kwh=Decimal(kwh),
            direction=ReadingDirection.IN, resolution=ReadingResolution.FIFTEEN_MIN,
        )
        return participant

    def test_zev_wide_call_breaks_down_per_participant(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        small = self._consumer(zev, "Small", "2.0000")
        big = self._consumer(zev, "Big", "8.0000")

        result = _structured(call_tool(owner_mcp_client, "consumption_summary", {
            "zev_id": str(zev.id), "date_from": "2026-01-01", "date_to": "2026-01-31",
        }))

        assert [p["participant_id"] for p in result["participants"]] == [str(big.id), str(small.id)]
        top = result["participants"][0]
        assert set(top) == {
            "participant_id", "participant_name", "consumed_kwh", "from_zev_kwh",
            "from_grid_kwh", "produced_kwh", "local_share_pct", "has_behind_meter_generation",
            "gross_self_sufficiency_pct", "gross_self_consumption_pct", "gross_coverage_pct",
        }
        assert top["gross_self_sufficiency_pct"] is None
        assert top["consumed_kwh"] == 8.0
        assert top["local_share_pct"] == 0.0
        assert top["has_behind_meter_generation"] is False
        assert result["totals"]["consumed_kwh"] == 10.0
        assert result["totals"]["has_behind_meter_generation"] is False

    def test_net_metered_participant_has_null_local_share(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        producer = ParticipantFactory(zev=zev, first_name="Producer", last_name="Test", valid_from=date(2026, 1, 1))
        meter = MeteringPointFactory(
            zev=zev, meter_type="bidirectional", has_behind_meter_generation=True,
        )
        MeteringPointAssignmentFactory(metering_point=meter, participant=producer, valid_from=date(2026, 1, 1))
        MeterReading.objects.create(
            metering_point=meter, timestamp=datetime(2026, 1, 10, 18, 0, tzinfo=timezone.utc),
            energy_kwh=Decimal("3.0000"), direction=ReadingDirection.IN,
            resolution=ReadingResolution.FIFTEEN_MIN,
        )

        result = _structured(call_tool(owner_mcp_client, "consumption_summary", {
            "zev_id": str(zev.id), "date_from": "2026-01-01", "date_to": "2026-01-31",
        }))

        row = next(p for p in result["participants"] if p["participant_id"] == str(producer.id))
        assert row["has_behind_meter_generation"] is True
        assert row["local_share_pct"] is None
        assert result["totals"]["has_behind_meter_generation"] is True

    def test_participant_call_is_scoped_and_has_no_breakdown(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        self._consumer(zev, "Small", "2.0000")
        big = self._consumer(zev, "Big", "8.0000")

        result = _structured(call_tool(owner_mcp_client, "consumption_summary", {
            "zev_id": str(zev.id), "date_from": "2026-01-01", "date_to": "2026-01-31",
            "participant_id": str(big.id),
        }))

        assert "participants" not in result
        assert result["participant_id"] == str(big.id)
        assert result["totals"]["consumed_kwh"] == 8.0

    def test_participant_without_readings_is_not_given_zev_totals(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        self._consumer(zev, "Big", "8.0000")
        idle = ParticipantFactory(zev=zev, valid_from=date(2026, 1, 1))

        result = _structured(call_tool(owner_mcp_client, "consumption_summary", {
            "zev_id": str(zev.id), "date_from": "2026-01-01", "date_to": "2026-01-31",
            "participant_id": str(idle.id),
        }))

        assert result["totals"]["consumed_kwh"] == 0.0
        assert result["series"] == []
        assert "note" in result

    def test_hour_bucket_within_a_week(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        self._consumer(zev, "Big", "8.0000")

        result = _structured(call_tool(owner_mcp_client, "consumption_summary", {
            "zev_id": str(zev.id), "date_from": "2026-01-10", "date_to": "2026-01-16", "bucket": "hour",
        }))

        assert result["bucket"] == "hour"
        assert [e["bucket"][:13] for e in result["series"]] == ["2026-01-10T18"]

    def test_hour_bucket_over_a_week_is_rejected(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        response = call_tool(owner_mcp_client, "consumption_summary", {
            "zev_id": str(zev.id), "date_from": "2026-01-01", "date_to": "2026-01-08", "bucket": "hour",
        })
        assert _is_error(response) is True


    @staticmethod
    def _net_metered_participant(zev, with_source=True):
        from datetime import timedelta

        from accounts.models import FeatureFlag
        from allocation.validity import period_start_dt
        from metering.models import SupplementaryReading, SupplementarySource

        FeatureFlag.objects.update_or_create(
            name=FeatureFlag.SUPPLEMENTARY_ENERGY_DATA_ENABLED, defaults={"enabled": True}
        )
        participant = ParticipantFactory(zev=zev, first_name="Net", last_name="Metered", valid_from=date(2026, 1, 1))
        meter = MeteringPointFactory(zev=zev, meter_type="bidirectional", has_behind_meter_generation=True)
        MeteringPointAssignmentFactory(metering_point=meter, participant=participant, valid_from=date(2026, 1, 1))
        start = period_start_dt(date(2026, 1, 10))
        end = period_start_dt(date(2026, 1, 11))
        stamps = [start + timedelta(minutes=15 * i) for i in range(96)]
        for stamp in stamps:
            MeterReading.objects.create(metering_point=meter, timestamp=stamp, energy_kwh=Decimal("0.1"),
                                        direction=ReadingDirection.IN, resolution=ReadingResolution.FIFTEEN_MIN)
        if with_source:
            source = SupplementarySource.objects.create(
                metering_point=meter, participant=participant, provider="push",
                covers_from=start, synced_through=end,
            )
            for stamp in stamps:
                SupplementaryReading.objects.create(
                    source=source, metering_point=meter, timestamp=stamp, consumption_kwh=Decimal("0.4"),
                    production_kwh=Decimal("1.2"), import_kwh=Decimal("0.1"), export_kwh=Decimal("0.9"),
                )
        return participant

    def test_gross_figures_come_from_the_participants_own_system(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        participant = self._net_metered_participant(zev)

        result = _structured(call_tool(owner_mcp_client, "consumption_summary", {
            "zev_id": str(zev.id), "date_from": "2026-01-10", "date_to": "2026-01-10", "bucket": "day",
        }))

        entry = next(p for p in result["participants"] if p["participant_id"] == str(participant.id))
        assert entry["local_share_pct"] is None  # the meter-based figure stays withheld
        assert entry["gross_self_sufficiency_pct"] == 75.0
        assert entry["gross_self_consumption_pct"] == 25.0
        assert entry["gross_coverage_pct"] == 100.0

    def test_a_selected_participant_gets_the_gross_figures_in_the_totals(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        participant = self._net_metered_participant(zev)

        result = _structured(call_tool(owner_mcp_client, "consumption_summary", {
            "zev_id": str(zev.id), "date_from": "2026-01-10", "date_to": "2026-01-10", "bucket": "day",
            "participant_id": str(participant.id),
        }))

        assert result["totals"]["self_sufficiency_pct"] is None
        assert result["totals"]["gross_self_sufficiency_pct"] == 75.0
        assert result["totals"]["gross_coverage_pct"] == 100.0

    def test_gross_figures_are_null_without_a_source(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        participant = self._net_metered_participant(zev, with_source=False)

        result = _structured(call_tool(owner_mcp_client, "consumption_summary", {
            "zev_id": str(zev.id), "date_from": "2026-01-10", "date_to": "2026-01-10",
        }))

        entry = next(p for p in result["participants"] if p["participant_id"] == str(participant.id))
        assert entry["gross_self_sufficiency_pct"] is None
        assert entry["gross_coverage_pct"] is None

    def test_gross_figures_are_null_while_the_feature_is_off(self, owner_mcp_client, owner_user):
        from accounts.models import FeatureFlag

        zev = ZevFactory(owner=owner_user)
        participant = self._net_metered_participant(zev)
        FeatureFlag.objects.filter(name=FeatureFlag.SUPPLEMENTARY_ENERGY_DATA_ENABLED).update(enabled=False)

        result = _structured(call_tool(owner_mcp_client, "consumption_summary", {
            "zev_id": str(zev.id), "date_from": "2026-01-10", "date_to": "2026-01-10",
        }))

        entry = next(p for p in result["participants"] if p["participant_id"] == str(participant.id))
        assert entry["gross_self_sufficiency_pct"] is None


class TestConsumptionProfile:
    @staticmethod
    def _participant_with_reading(zev, kwh="10.0000"):
        participant = ParticipantFactory(zev=zev, valid_from=date(2026, 1, 1))
        meter = MeteringPointFactory(zev=zev, meter_type="consumption")
        MeteringPointAssignmentFactory(metering_point=meter, participant=participant, valid_from=date(2026, 1, 1))
        MeterReading.objects.create(
            metering_point=meter, timestamp=datetime(2026, 1, 10, 18, 0, tzinfo=ZoneInfo("Europe/Zurich")),
            energy_kwh=kwh, direction=ReadingDirection.IN, resolution=ReadingResolution.FIFTEEN_MIN,
        )
        return participant

    def _args(self, zev, participant, **extra):
        return {"zev_id": str(zev.id), "participant_id": str(participant.id),
                "date_from": "2026-01-01", "date_to": "2026-01-10", **extra}

    def test_profile_shape_peak_and_daily_average(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        participant = self._participant_with_reading(zev)

        result = _structured(call_tool(owner_mcp_client, "consumption_profile", self._args(zev, participant)))

        assert len(result["profile"]) == 24
        assert set(result["profile"][0]) == {"hour", "from_zev_kwh", "from_grid_kwh", "total_kwh"}
        # One 10 kWh reading averaged over the 10-day range, all from the grid
        # (the ZEV has no production).
        assert result["peak_hour"] == 18
        assert result["profile"][18]["total_kwh"] == 1.0
        assert result["average_daily_kwh"] == 1.0
        assert result["local_share_pct"] == 0.0

    def test_net_metered_participant_has_null_local_share(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        participant = ParticipantFactory(zev=zev, valid_from=date(2026, 1, 1))
        meter = MeteringPointFactory(
            zev=zev, meter_type="bidirectional", has_behind_meter_generation=True,
        )
        MeteringPointAssignmentFactory(metering_point=meter, participant=participant, valid_from=date(2026, 1, 1))
        MeterReading.objects.create(
            metering_point=meter, timestamp=datetime(2026, 1, 10, 18, 0, tzinfo=ZoneInfo("Europe/Zurich")),
            energy_kwh=Decimal("10.0000"), direction=ReadingDirection.IN, resolution=ReadingResolution.FIFTEEN_MIN,
        )

        result = _structured(call_tool(owner_mcp_client, "consumption_profile", self._args(zev, participant)))

        assert result["has_behind_meter_generation"] is True
        assert result["local_share_pct"] is None

    def test_no_readings_returns_null_profile_with_note(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        participant = ParticipantFactory(zev=zev, valid_from=date(2026, 1, 1))

        result = _structured(call_tool(owner_mcp_client, "consumption_profile", self._args(zev, participant)))
        assert result["profile"] is None
        assert "note" in result

    def test_daily_total_has_no_peak_hour(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        participant = self._participant_with_reading(zev)
        MeterReading.objects.filter(metering_point__zev=zev).update(
            resolution=ReadingResolution.DAILY, timestamp=datetime(2026, 1, 10, tzinfo=ZoneInfo("Europe/Zurich")),
        )

        result = _structured(call_tool(owner_mcp_client, "consumption_profile", self._args(zev, participant)))
        assert result["profile"] is None
        assert "peak_hour" not in result
        assert "daily" in result["note"]

    def test_participant_is_required(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        response = call_tool(owner_mcp_client, "consumption_profile", {
            "zev_id": str(zev.id), "date_from": "2026-01-01", "date_to": "2026-01-10",
        })
        assert response.json()["error"]["code"] == -32602

    def test_participant_from_another_zev_is_an_error(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        other_participant = self._participant_with_reading(ZevFactory(owner=owner_user))

        response = call_tool(owner_mcp_client, "consumption_profile", self._args(zev, other_participant))
        assert _is_error(response) is True

    def test_owner_cannot_read_another_owners_zev(self, zev, owner_mcp_client):
        zev = ZevFactory()
        participant = self._participant_with_reading(zev)

        response = call_tool(owner_mcp_client, "consumption_profile", self._args(zev, participant))
        assert _is_error(response) is True
        assert "profile" not in str(response.json()["result"].get("structuredContent", {}))

    def test_span_over_400_days_is_rejected(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        participant = ParticipantFactory(zev=zev)
        response = call_tool(owner_mcp_client, "consumption_profile",
                             self._args(zev, participant, date_from="2025-01-01", date_to="2026-06-01"))
        assert _is_error(response) is True


class TestDataGaps:
    def test_metering_point_with_no_readings_is_fully_incomplete(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        participant = ParticipantFactory(zev=zev)
        mp = MeteringPointFactory(zev=zev, meter_id="CH-TEST-0001")
        MeteringPointAssignmentFactory(metering_point=mp, participant=participant)

        result = _structured(call_tool(owner_mcp_client, "data_gaps", {
            "zev_id": str(zev.id), "date_from": "2026-01-01", "date_to": "2026-01-05",
        }))
        assert len(result["metering_points"]) == 1
        point = result["metering_points"][0]
        assert point["meter_id"] == "CH-TEST-0001"
        assert point["completeness_pct"] == 0
        assert point["missing_days"] == 5

        MeterReading.objects.create(metering_point=mp, timestamp=datetime(2026, 1, 5, 12, tzinfo=timezone.utc),
                                     energy_kwh=1, resolution=ReadingResolution.HOURLY)
        point, = _structured(call_tool(owner_mcp_client, "data_gaps", {
            "zev_id": str(zev.id), "date_from": "2026-01-01", "date_to": "2026-01-05",
        }))["metering_points"]
        assert (point["missing_days"], point["partial_days"]) == (4, 1)
        assert [gap["kind"] for gap in point["gaps"]] == ["missing", "partial"]

    def test_only_incomplete_false_still_lists_a_complete_point(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        MeteringPointFactory(zev=zev)
        result = _structured(call_tool(owner_mcp_client, "data_gaps", {
            "zev_id": str(zev.id), "only_incomplete": False,
        }))
        assert len(result["metering_points"]) == 1


class TestAuditQuery:
    def test_returns_events_within_scope(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        # Generate a real mcp.tool.call event to query for.
        call_tool(owner_mcp_client, "period_readiness", {"zev_id": str(zev.id)})

        result = _structured(call_tool(owner_mcp_client, "audit_query", {"zev_id": str(zev.id)}))
        assert any(e["action_type"] == "mcp.tool.call" for e in result["events"])
        event = result["events"][0]
        assert "metadata" not in event
        assert "ip_address" not in event

    def test_limit_caps_results(self, owner_mcp_client, owner_user):
        # A zev_owner only sees audit events attached to a ZEV they own
        # (BaseAuditEventView._base_queryset) — a zev-less event (e.g. from
        # list_zevs, which takes no zev_id) would never show up here at all,
        # so this generates events that carry one.
        zev = ZevFactory(owner=owner_user)
        for _ in range(3):
            call_tool(owner_mcp_client, "period_readiness", {"zev_id": str(zev.id)})
        result = _structured(call_tool(owner_mcp_client, "audit_query", {"limit": 1.0}))
        assert len(result["events"]) == 1

    def test_audit_budget_is_shared_with_browser_and_reported_as_tool_error(self, owner_mcp_client, owner_user, monkeypatch):
        cache.clear()
        monkeypatch.setattr(AuditListThrottle, "THROTTLE_RATES", {"audit_list": "1/minute"})
        zev = ZevFactory(owner=owner_user)
        from audit.models import AuditEvent, AuditActionCategory
        AuditEvent.objects.create(zev=zev, action_category=AuditActionCategory.SYSTEM,
                                  action_type="system.test", target_type="test", summary="Visible event")
        try:
            first = _structured(call_tool(owner_mcp_client, "audit_query", {"zev_id": str(zev.pk)}))
            assert len(first["events"]) == 1
            browser = APIClient()
            authenticate(browser, owner_user)
            assert browser.get("/api/v1/audit/events/").status_code == 429
            result = _tool_result(call_tool(owner_mcp_client, "audit_query", {"zev_id": str(zev.pk)}))
            assert result["isError"] is True
            assert "throttled" in result["content"][0]["text"].lower()
            assert "events" not in result["structuredContent"]
            assert "throttled" in result["structuredContent"]["error"].lower()
        finally:
            cache.clear()
