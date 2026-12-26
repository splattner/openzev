from decimal import Decimal
from uuid import UUID

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from accounts.models import UserRole
from invoices.models import EmailLog, Invoice, InvoiceItem, InvoiceStatus
from invoices.serializers import InvoiceSerializer
from invoices.test_helpers import make_invoice, make_participant, make_user, make_zev
from tariffs.models import TariffCategory


class InvoiceDescriptionSerializationTests(TestCase):
    def test_serializer_strips_period_suffix_for_legacy_item_descriptions(self):
        owner = make_user("desc_owner", UserRole.USER)
        zev = make_zev(owner, "Description ZEV")
        participant = make_participant(zev, first="Des", last="Crip")
        invoice = make_invoice(zev, participant, InvoiceStatus.DRAFT)

        InvoiceItem.objects.create(
            invoice=invoice,
            item_type=InvoiceItem.ItemType.GRID_ENERGY,
            tariff_category=TariffCategory.GRID_FEES,
            description="Grid usage fee 2026-01-01 – 2026-01-31",
            quantity_kwh=Decimal("4.0000"),
            unit="kWh",
            unit_price_chf=Decimal("0.05000"),
            total_chf=Decimal("0.20"),
        )

        serialized = InvoiceSerializer(invoice).data

        self.assertEqual(serialized["items"][0]["description"], "Grid usage fee")


class InvoiceListPayloadTests(TestCase):
    """Only detail and period responses include items and email logs."""

    def setUp(self):
        self.owner = make_user("list_payload_owner", UserRole.USER)
        self.zev = make_zev(self.owner, "List Payload ZEV")
        self.participant = make_participant(self.zev, first="List", last="Payload")
        self.invoice = make_invoice(self.zev, self.participant, InvoiceStatus.DRAFT)
        InvoiceItem.objects.create(
            invoice=self.invoice,
            item_type=InvoiceItem.ItemType.GRID_ENERGY,
            tariff_category=TariffCategory.GRID_FEES,
            description="Grid usage fee",
            quantity_kwh=Decimal("4.0000"),
            unit="kWh",
            unit_price_chf=Decimal("0.05000"),
            total_chf=Decimal("0.20"),
        )
        self.log = EmailLog.objects.create(
            id=UUID(int=1),
            invoice=self.invoice,
            recipient="list@example.com",
            subject="Invoice",
            status=EmailLog.Status.SENT,
        )
        unlogged = make_participant(self.zev, first="No", last="Logs")
        self.no_log_invoice = make_invoice(self.zev, unlogged, InvoiceStatus.SENT)

    def _add_tied_retry(self):
        retry = EmailLog.objects.create(
            id=UUID(int=2), invoice=self.invoice, recipient=self.log.recipient,
            subject="Retry", status=EmailLog.Status.FAILED,
        )
        EmailLog.objects.filter(pk=retry.pk).update(created_at=self.log.created_at)
        return retry

    def _client(self):
        client = APIClient()
        client.force_authenticate(self.owner)
        return client

    def _assert_latest_email_annotations(self, queries):
        # Prefetched logs can mask missing annotations in the serialized response.
        self.assertTrue(any(
            'AS "last_email_status"' in q["sql"] and 'AS "last_email_log_id"' in q["sql"] for q in queries
        ), "Expected both latest email annotations in the same invoice query")

    @staticmethod
    def _standalone_email_log_queries(captured) -> list[str]:
        return [
            q["sql"]
            for q in captured
            if "INVOICES_EMAILLOG" in q["sql"].upper()
            and "LAST_EMAIL_STATUS" not in q["sql"].upper()
        ]

    def test_list_omits_the_nested_items_and_email_logs(self):
        resp = self._client().get("/api/v1/invoices/invoices/")

        self.assertEqual(resp.status_code, 200)
        row = resp.json()["results"][0]
        self.assertNotIn("items", row)
        self.assertNotIn("email_logs", row)

    def test_list_keeps_every_field_its_consumers_read(self):
        """AdminInvoicesContent and DashboardPage columns — dropping any of these
        would blank a column rather than just shrink the payload."""
        resp = self._client().get("/api/v1/invoices/invoices/")

        row = resp.json()["results"][0]
        for field in (
            "id",
            "invoice_number",
            "zev_name",
            "participant_name",
            "period_start",
            "period_end",
            "total_chf",
            "status",
            "pdf_url",
            "due_date",
        ):
            self.assertIn(field, row, f"list row lost {field}")

    def test_retrieve_still_returns_items_and_email_logs(self):
        resp = self._client().get(f"/api/v1/invoices/invoices/{self.invoice.pk}/")

        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(len(body["items"]), 1)
        self.assertEqual(len(body["email_logs"]), 1)

    def test_period_overview_returns_invoice_lines_logs_and_latest_attempt(self):
        latest = self._add_tied_retry()
        self.invoice.total_chf = Decimal("0.00")
        self.invoice.save(update_fields=["total_chf"])
        InvoiceItem.objects.create(
            invoice=self.invoice, item_type=InvoiceItem.ItemType.CREDIT, description="Solar credit",
            quantity_kwh=Decimal("4.0000"), unit_price_chf=Decimal("-0.05000"),
            total_chf=Decimal("-0.20"), sort_order=1,
        )
        self.no_log_invoice.total_chf = Decimal("0.00")
        self.no_log_invoice.save(update_fields=["total_chf"])

        with CaptureQueriesContext(connection) as queries:
            response = self._client().get(
                "/api/v1/invoices/invoices/period-overview/",
                {"zev_id": str(self.zev.id), "period_start": "2026-01-01", "period_end": "2026-01-31"},
            )

        self.assertEqual(response.status_code, 200)
        self._assert_latest_email_annotations(queries)
        overview = response.json()
        for row in overview["rows"]:
            invoice = row["invoice"]
            self.assertEqual(invoice["participant"], row["participant_id"])
            for field in ("period_start", "period_end"):
                self.assertEqual(invoice[field], overview[field])
            self.assertEqual(invoice["zev"], overview["zev_id"])

        invoices = {row["invoice"]["id"]: row["invoice"] for row in overview["rows"]}
        logged = invoices[str(self.invoice.pk)]
        items = logged["items"]
        self.assertEqual([item["total_chf"] for item in items], ["0.20", "-0.20"])
        self.assertEqual(items[1]["quantity_kwh"], "4.0000")
        self.assertEqual(items[1]["unit_price_chf"], "-0.05000")
        self.assertCountEqual([log["status"] for log in logged["email_logs"]], ["sent", "failed"])
        self.assertEqual(logged["last_email_status"], latest.status)
        self.assertEqual(logged["last_email_log_id"], str(latest.pk))
        unlogged = invoices[str(self.no_log_invoice.pk)]
        self.assertEqual(unlogged["items"], [])
        self.assertEqual(unlogged["total_chf"], "0.00")
        self.assertIsNone(unlogged["last_email_status"])
        self.assertIsNone(unlogged["last_email_log_id"])

    def test_list_annotates_latest_email_without_prefetching_items_or_logs(self):
        with CaptureQueriesContext(connection) as queries:
            response = self._client().get("/api/v1/invoices/invoices/")

        self.assertEqual(response.status_code, 200)
        self._assert_latest_email_annotations(queries)
        self.assertNotIn("invoices_invoiceitem", " ".join(q["sql"] for q in queries))
        self.assertEqual(self._standalone_email_log_queries(queries), [])
        by_id = {row["id"]: row for row in response.data["results"]}
        self.assertEqual(by_id[str(self.invoice.id)]["last_email_log_id"], str(self.log.pk))
        self.assertIsNone(by_id[str(self.no_log_invoice.id)]["last_email_log_id"])

    def test_annotated_null_row_stays_constant_query_count(self):
        """An annotated null must never trigger a per-invoice fallback."""
        def capture():
            with CaptureQueriesContext(connection) as ctx:
                resp = self._client().get("/api/v1/invoices/invoices/")
            self.assertEqual(resp.status_code, 200)
            rows = resp.json()["results"]
            self.assertEqual(
                self._standalone_email_log_queries(ctx.captured_queries),
                [],
                "no-log invoices must not trigger standalone email-log queries",
            )
            return len(ctx.captured_queries), rows

        base_queries, rows = capture()
        by_id = {row["id"]: row for row in rows}
        self.assertEqual(
            by_id[str(self.no_log_invoice.id)]["last_email_status"], None
        )
        self.assertEqual(by_id[str(self.invoice.id)]["last_email_status"], "sent")

        # Grow the number of no-log invoices — the query count must not move.
        for i in range(3):
            participant = make_participant(self.zev, first=f"Grow{i}", last="Logs")
            make_invoice(self.zev, participant, InvoiceStatus.SENT)
        grown_queries, _ = capture()
        self.assertEqual(grown_queries, base_queries)

    def test_retrieve_still_prefetches_the_nested_relations(self):
        """The detail read renders them, so it must still fetch them — the
        list-only narrowing must not turn detail into an N+1."""
        with CaptureQueriesContext(connection) as ctx:
            resp = self._client().get(f"/api/v1/invoices/invoices/{self.invoice.pk}/")

        self.assertEqual(resp.status_code, 200)
        touched = " ".join(q["sql"] for q in ctx.captured_queries)
        self.assertIn("invoices_invoiceitem", touched)
        self.assertIn("invoices_emaillog", touched)
        self.assertEqual(len(self._standalone_email_log_queries(ctx.captured_queries)), 1)
        self.assertEqual(resp.data["last_email_log_id"], str(self.log.pk))

    def test_prefetched_latest_email_fields_do_not_query_and_agree_on_ties(self):
        latest = self._add_tied_retry()
        for invoice_id, expected in ((self.invoice.pk, latest), (self.no_log_invoice.pk, None)):
            invoice = Invoice.objects.prefetch_related("email_logs").get(pk=invoice_id)
            serializer = InvoiceSerializer()
            with self.assertNumQueries(0):
                self.assertEqual(serializer.get_last_email_status(invoice), expected.status if expected else None)
                self.assertEqual(serializer.get_last_email_log_id(invoice), str(expected.pk) if expected else None)
