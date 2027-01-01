"""Coverage for unauthenticated invoice access (spec §5.1, §9, §12).

The tests that matter most here are the negative ones. This endpoint is served
without a session on the strength of a single claim — that a response describes
only the invoice the reader is holding — so the suite spends most of its effort
asserting the response stays that narrow and that every failure is
indistinguishable from every other.
"""
from datetime import date, datetime, timedelta, timezone as dt_timezone
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import UserRole
from accounts.throttling import InvoiceLinkThrottle, MagicLinkRequestThrottle
from audit.models import AuditEvent, AuditEventSource
from config.logging import Event, SafeFormatter
from inbox.producers import deliver_invoice_document
from metering.models import MeterReading, ReadingDirection
from testing.helpers import authenticate, delivered_token, make_user
from testing.public_links import malformed_credentials, malformed_link_bodies, wrong_secret
from zev.models import MeteringPoint, MeteringPointAssignment, ZevAccessGrant, ZevAccessRole

from . import access_tokens
from .models import InvoiceItem, InvoiceStatus
from .test_helpers import make_invoice, make_participant, make_zev

PUBLIC_URL = "/api/v1/public/invoices/{prefix}/"
PUBLIC_PDF_URL = "/api/v1/public/invoices/{prefix}/pdf/"
PUBLIC_CHARTS_URL = "/api/v1/public/invoices/{prefix}/charts/"
REVOKE_URL = "/api/v1/invoices/invoices/{pk}/revoke-access/"
DETAIL_URL = "/api/v1/invoices/invoices/{pk}/"


class PublicInvoiceTestCase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.owner = make_user("pia_owner", UserRole.USER)
        self.zev = make_zev(self.owner, "Access ZEV")
        self.zev.participant_invoice_access = True
        self.zev.save()

        self.participant = make_participant(self.zev, first="Anna", last="Muster")
        self.invoice = make_invoice(self.zev, self.participant, InvoiceStatus.SENT)
        self.invoice.total_local_kwh = Decimal("320.5000")
        self.invoice.total_grid_kwh = Decimal("180.0000")
        self.invoice.total_chf = Decimal("238.87")
        self.invoice.save()
        InvoiceItem.objects.create(
            invoice=self.invoice, item_type=InvoiceItem.ItemType.LOCAL_ENERGY,
            description="Solarstrom ZEV", quantity_kwh=Decimal("320.5000"),
            unit="kWh", total_chf=Decimal("72.11"),
        )

        self.token = access_tokens.get_or_create_for_invoice(self.invoice)
        self.secret = self.token.secret

    def _get(self, prefix=None, secret=None, url=PUBLIC_URL):
        return self.client.get(
            url.format(prefix=prefix or self.token.prefix),
            HTTP_AUTHORIZATION=f"Bearer {self.secret if secret is None else secret}",
        )


class PublicInvoiceAccessTests(PublicInvoiceTestCase):
    def test_valid_token_returns_the_invoice(self):
        resp = self._get()

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Cache-Control"], "private, no-store")
        self.assertEqual(resp.json()["invoice_number"], self.invoice.invoice_number)
        self.assertEqual(resp.json()["total_chf"], "238.87")

    def test_wrong_secret_is_indistinguishable_from_unknown_prefix(self):
        mismatch = self._get(secret=wrong_secret(self.secret))
        unknown_prefix = self._get(prefix="ffffffffffffffff")

        self.assertEqual(mismatch.status_code, 404)
        self.assertEqual(unknown_prefix.status_code, 404)
        self.assertEqual(mismatch.json(), unknown_prefix.json())

    def test_malformed_links_get_the_same_404_on_all_reads(self):
        for url in (PUBLIC_URL, PUBLIC_PDF_URL, PUBLIC_CHARTS_URL):
            for case, prefix, secret in (
                ("non-ASCII secret", self.token.prefix, "é" + self.secret[1:]),
                ("trailing newline", self.token.prefix, self.secret + "\n"),
                ("null byte in prefix", "\x00" + self.token.prefix[1:], self.secret),
            ):
                with self.subTest(url=url, case=case):
                    response = self._get(prefix=prefix, secret=secret, url=url)
                    self.assertEqual(response.status_code, 404)
                    self.assertEqual(response.json(), {"detail": "This link is not valid."})

        self.token.refresh_from_db()
        self.assertIsNone(self.token.last_used_at)
        self.assertFalse(AuditEvent.objects.filter(action_type="invoice_link.viewed").exists())

    def test_missing_secret_is_404(self):
        resp = self.client.get(PUBLIC_URL.format(prefix=self.token.prefix))
        self.assertEqual(resp.status_code, 404)

    def test_revoked_token_is_404(self):
        access_tokens.revoke_active_for_invoice(self.invoice)
        self.assertEqual(self._get().status_code, 404)

    def test_zev_not_opted_in_is_404(self):
        self.zev.participant_invoice_access = False
        self.zev.save()
        self.assertEqual(self._get().status_code, 404)

    def test_disabled_zev_is_404_indistinguishable_from_not_opted_in(self):
        """A bearer of an old link must not learn the ZEV was disabled."""
        self.zev.disabled_at = timezone.now()
        self.zev.save()
        disabled = self._get()
        self.zev.disabled_at = None
        self.zev.participant_invoice_access = False
        self.zev.save()
        not_opted_in = self._get()

        self.assertEqual(disabled.status_code, 404)
        self.assertEqual(disabled.json(), not_opted_in.json())

    def test_disabled_zev_pdf_link_is_404(self):
        self.zev.disabled_at = timezone.now()
        self.zev.save()
        resp = self._get(url=PUBLIC_PDF_URL)
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(resp["Cache-Control"], "private, no-store")

    def test_private_reads_reject_url_secrets_even_with_a_valid_header(self):
        for path in (PUBLIC_URL, PUBLIC_PDF_URL, PUBLIC_CHARTS_URL):
            url = path.format(prefix=self.token.prefix)
            for headers in ({}, {"HTTP_AUTHORIZATION": f"Bearer {self.secret}"}):
                with self.subTest(path=path, header=bool(headers)):
                    response = self.client.get(url, {"s": self.secret}, **headers)
                    self.assertEqual(response.status_code, 404)
                    self.assertEqual(response["Cache-Control"], "private, no-store")
            for invalid in (f"Basic {self.secret}", "Bearer", "Bearer é"):
                self.assertEqual(self.client.get(url, HTTP_AUTHORIZATION=invalid).status_code, 404)

    def test_reprints_share_access_until_revoked_including_cached_charts_and_delivered_pdf(self):
        from urllib.parse import parse_qs, urlsplit

        delivered_pdf = b"%PDF-1.7 sent\n"
        deliver_invoice_document(self.invoice, delivered_pdf)
        reprint = urlsplit(access_tokens.public_url(access_tokens.get_or_create_for_invoice(self.invoice)))
        self.assertEqual(reprint.path, f"/i/{self.token.prefix}")
        self.assertEqual(parse_qs(reprint.fragment)["s"], [self.secret])
        paths = (PUBLIC_URL, PUBLIC_CHARTS_URL, PUBLIC_PDF_URL)
        for path in paths:
            response = self._get(url=path)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response["Cache-Control"], "private, no-store")
            if path == PUBLIC_URL:
                self.assertTrue(response.json()["has_pdf"])
            elif path == PUBLIC_PDF_URL:
                self.assertEqual(b"".join(response.streaming_content), delivered_pdf)

        manager = APIClient()
        manager.force_authenticate(self.owner)
        self.assertEqual(manager.post(REVOKE_URL.format(pk=self.invoice.pk)).status_code, 200)
        replacement = access_tokens.get_or_create_for_invoice(self.invoice)
        self.assertEqual(self.invoice.access_tokens.filter(revoked_at__isnull=True).count(), 1)
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(self._get(url=path).status_code, 404)
                self.assertEqual(self._get(replacement.prefix, self.secret, url=path).status_code, 404)
                response = self._get(replacement.prefix, replacement.secret, url=path)
                self.assertEqual(response.status_code, 200)
                if path == PUBLIC_PDF_URL:
                    self.assertEqual(b"".join(response.streaming_content), delivered_pdf)

    def test_no_session_is_created(self):
        """The endpoint authenticates nobody; it resolves a bearer to one row."""
        self._get()
        self.assertNotIn("sessionid", self.client.cookies)


class PublicInvoicePayloadTests(PublicInvoiceTestCase):
    """§9: the response must stay narrow, or the reason it needs no login dies."""

    def test_carries_no_other_invoice(self):
        other = make_invoice(self.zev, self.participant, InvoiceStatus.SENT)
        other.invoice_number = "OTHER-999"
        other.save()
        deliver_invoice_document(other, b"%PDF-1.7 other invoice\n")

        response = self._get()

        self.assertNotIn("OTHER-999", response.content.decode())
        self.assertIs(response.json()["has_pdf"], False)
        self.assertEqual(self._get(url=PUBLIC_PDF_URL).status_code, 404)

    def test_carries_no_other_participant(self):
        neighbour = make_participant(self.zev, first="Beat", last="Nachbar")
        make_invoice(self.zev, neighbour, InvoiceStatus.SENT)

        body = self._get().content.decode()

        self.assertNotIn("Nachbar", body)
        self.assertNotIn("Beat", body)

    def test_omits_contact_detail(self):
        self.participant.email = "anna@example.com"
        self.participant.save()

        body = self._get().content.decode()

        self.assertNotIn("anna@example.com", body)

    def test_reports_whether_the_invoice_is_paid(self):
        """The one field that can change after the paper was printed."""
        self.assertFalse(self._get().json()["is_paid"])

        self.invoice.status = InvoiceStatus.PAID
        self.invoice.save()

        self.assertTrue(self._get().json()["is_paid"])

    def test_partial_payment_does_not_change_the_public_invoice(self):
        self.invoice.total_chf = Decimal("80.00")
        self.invoice.credit_applied_chf = Decimal("12.33")
        self.invoice.due_rounding_chf = Decimal("-0.02")
        self.invoice.save()
        issued = self._get().json()
        self.assertEqual((issued["credit_applied_chf"], issued["amount_due_chf"]), ("12.33", "67.65"))
        for field in ("paid_chf", "outstanding_chf", "payments"):
            self.assertNotIn(field, issued)

        manager = APIClient()
        manager.force_authenticate(self.owner)
        booked = manager.post(
            f"{DETAIL_URL.format(pk=self.invoice.pk)}payments/",
            {"amount_chf": "10.00", "note": "Private"}, format="json",
        )
        self.assertEqual(booked.status_code, 201, booked.data)
        self.assertEqual((booked.data["paid_chf"], booked.data["outstanding_chf"]), ("10.00", "57.65"))
        self.assertEqual(self._get().json(), issued)

    def test_carries_the_due_date_so_the_page_can_tell_due_from_overdue(self):
        self.invoice.due_date = date(2026, 3, 15)
        self.invoice.save()

        self.assertEqual(self._get().json()["due_date"], "2026-03-15")

    def test_carries_the_consumption_figures(self):
        summary = self._get().json()["energy_summary"]

        self.assertEqual(summary["local_kwh"], "320.5")
        self.assertEqual(summary["grid_kwh"], "180.0")
        self.assertEqual(summary["local_share_pct"], "64")

    def test_energy_summary_is_null_without_consumption(self):
        """The same condition that prints no QR in the first place."""
        self.invoice.total_local_kwh = Decimal("0")
        self.invoice.total_grid_kwh = Decimal("0")
        self.invoice.save()

        self.assertIsNone(self._get().json()["energy_summary"])

    def test_names_the_language_the_invoice_was_issued_in(self):
        """The page renders in it; the reader's browser locale is not the answer."""
        self.zev.invoice_language = "fr"
        self.zev.save()

        self.assertEqual(self._get().json()["language"], "fr")

    def test_language_falls_back_to_german_like_the_pdf(self):
        self.zev.invoice_language = ""
        self.zev.save()

        self.assertEqual(self._get().json()["language"], "de")

    def test_the_payload_and_the_charts_agree_on_the_language(self):
        """One document, one language — the two routes must not drift apart."""
        from .views_public import _invoice_language

        self.zev.invoice_language = "it"
        self.zev.save()
        self.invoice.refresh_from_db()

        self.assertEqual(self._get().json()["language"], _invoice_language(self.invoice))

    def test_carries_the_line_items(self):
        items = self._get().json()["items"]

        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["description"], "Solarstrom ZEV")


class PublicInvoicePdfTests(PublicInvoiceTestCase):
    def _assert_public_pdf(self, expected: bytes | None):
        detail = self._get()
        self.assertEqual(detail.status_code, 200)
        self.assertIs(detail.json()["has_pdf"], expected is not None)

        response = self._get(url=PUBLIC_PDF_URL)
        if expected is None:
            self.assertEqual(response.status_code, 404)
            self.assertEqual(response.json(), {"detail": "This link is not valid."})
            return

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertEqual(b"".join(response.streaming_content), expected)

    def test_404_when_no_stored_pdf(self):
        """An unauthenticated caller must not be able to trigger a render."""
        with (
            patch("invoices.pdf.render_pdf") as render,
            patch("invoices.tasks.generate_invoice_pdf_task.delay") as enqueue,
            self.assertNoLogs("invoices.views_public", level="WARNING"),
        ):
            self._assert_public_pdf(None)
        render.assert_not_called()
        enqueue.assert_not_called()

    def test_streams_the_stored_pdf(self):
        self.invoice.pdf_file.save("x.pdf", ContentFile(b"%PDF-1.7\n"), save=True)
        self._assert_public_pdf(b"%PDF-1.7\n")

    def test_serves_the_delivered_snapshot_rather_than_the_current_file(self):
        """The invoice's own file is replaced when it is generated again; the inbox copy is what was sent."""
        deliver_invoice_document(self.invoice, b"%PDF-1.7 sent\n")
        self.invoice.pdf_file.save("later.pdf", ContentFile(b"%PDF-1.7 rendered again\n"), save=True)
        self._assert_public_pdf(b"%PDF-1.7 sent\n")

    def test_serves_the_delivered_snapshot_when_the_invoice_file_is_gone(self):
        """Marking an invoice as sent without a stored PDF creates an inbox copy only."""
        deliver_invoice_document(self.invoice, b"%PDF-1.7 sent\n")
        self._assert_public_pdf(b"%PDF-1.7 sent\n")

    def test_detail_closes_the_snapshot_without_reading_it(self):
        deliver_invoice_document(self.invoice, b"%PDF-1.7 sent\n")
        stream = BytesIO(b"%PDF-1.7 sent\n")
        with (
            patch.object(default_storage, "open", return_value=stream),
            patch.object(stream, "read") as read,
        ):
            self.assertIs(self._get().json()["has_pdf"], True)
        read.assert_not_called()
        self.assertTrue(stream.closed)

    def test_a_missing_snapshot_file_falls_back_to_the_invoice_file(self):
        document, _ = deliver_invoice_document(self.invoice, b"%PDF-1.7 sent\n")
        default_storage.delete(document.file.name)
        self.invoice.pdf_file.save("x.pdf", ContentFile(b"%PDF-1.7 current\n"), save=True)
        self._assert_public_pdf(b"%PDF-1.7 current\n")

    def test_missing_snapshot_without_a_fallback(self):
        document, _ = deliver_invoice_document(self.invoice, b"%PDF-1.7 sent\n")
        default_storage.delete(document.file.name)
        self._assert_public_pdf(None)

    def test_missing_invoice_file_with_a_stale_filename(self):
        self.invoice.pdf_file.save("x.pdf", ContentFile(b"%PDF-1.7\n"), save=True)
        default_storage.delete(self.invoice.pdf_file.name)
        self._assert_public_pdf(None)

    def test_unavailable_snapshot_and_invoice_file(self):
        deliver_invoice_document(self.invoice, b"%PDF-1.7 sent\n")
        self.invoice.pdf_file.save("x.pdf", ContentFile(b"%PDF-1.7 current\n"), save=True)
        with patch("inbox.models.DeliveredDocument.open_file", side_effect=ValueError):
            self._assert_public_pdf(b"%PDF-1.7 current\n")
        with (
            patch.object(default_storage, "open", side_effect=PermissionError(self.secret)),
            self.assertLogs("invoices.views_public", level="WARNING") as logs,
        ):
            self._assert_public_pdf(None)

        self.assertEqual({record.msg for record in logs.records}, {
            Event.PUBLIC_SNAPSHOT_OPEN_FAILED, Event.PUBLIC_INVOICE_PDF_OPEN_FAILED,
        })
        for record in logs.records:
            self.assertEqual(record.invoice_id, self.invoice.pk)
            self.assertEqual(record.zev_id, self.zev.pk)
            self.assertIs(record.exception_class, PermissionError)
            self.assertNotIn(self.secret, SafeFormatter("json").format(record))

    def test_pdf_downloads_sanitize_legacy_invoice_numbers(self):
        self.invoice.invoice_number = 'INV"\\old\r\n'
        self.invoice.pdf_file.save("legacy.pdf", ContentFile(b"%PDF-1.7\n"), save=True)
        owner_client = APIClient()
        authenticate(owner_client, self.owner)
        for client, url, headers in (
            (self.client, PUBLIC_PDF_URL.format(prefix=self.token.prefix), {"HTTP_AUTHORIZATION": f"Bearer {self.secret}"}),
            (owner_client, f"/api/v1/invoices/invoices/{self.invoice.pk}/pdf/", {}),
        ):
            with self.subTest(url=url):
                response = client.get(url, **headers)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response["Cache-Control"], "private, no-store")
                self.assertEqual(response["Content-Type"], "application/pdf")
                self.assertEqual(response["Content-Disposition"], 'inline; filename="INV\\"_old.pdf"')
                self.assertEqual(b"".join(response.streaming_content), b"%PDF-1.7\n")

    def test_wrong_secret_is_404(self):
        deliver_invoice_document(self.invoice, b"%PDF-1.7 sent\n")
        with patch.object(default_storage, "open") as open_file:
            for url in (PUBLIC_URL, PUBLIC_PDF_URL):
                self.assertEqual(self._get(secret=wrong_secret(self.secret), url=url).status_code, 404)
        open_file.assert_not_called()


class InvoiceAccessTokenTests(PublicInvoiceTestCase):
    def test_malformed_credentials_are_rejected_before_lookup(self):
        with self.assertNumQueries(0):
            for prefix, secret in malformed_credentials(self.token.prefix, self.secret):
                with self.subTest(prefix=prefix, secret=secret):
                    self.assertIsNone(access_tokens.resolve(prefix, secret))

    def test_malformed_stored_secret_is_rejected(self):
        self.token.secret = "é" * 43
        self.token.save(update_fields=["secret_encrypted"])
        self.assertIsNone(access_tokens.resolve(self.token.prefix, self.secret))

    def test_token_is_stable_across_regeneration(self):
        """A regenerated PDF must carry the same QR as the copy in the post."""
        again = access_tokens.get_or_create_for_invoice(self.invoice)

        self.assertEqual(again.pk, self.token.pk)
        self.assertEqual(again.secret, self.secret, "the link must be reprintable")

    def test_revoke_then_mint_produces_a_new_token(self):
        access_tokens.revoke_active_for_invoice(self.invoice)

        fresh = access_tokens.get_or_create_for_invoice(self.invoice)

        self.assertNotEqual(fresh.prefix, self.token.prefix)
        self.assertNotEqual(fresh.secret, self.secret)
        self.assertEqual(self._get().status_code, 404, "the printed link is dead")

    def test_public_url_carries_prefix_and_secret(self):
        url = access_tokens.public_url(self.token)

        self.assertIn(f"/i/{self.token.prefix}", url)
        self.assertIn("s=", url)
        # Round-trips: what is printed is what resolves.
        from urllib.parse import parse_qs, urlparse

        self.assertEqual(urlparse(url).query, "")
        self.assertNotIn(self.secret, url.split("#")[0])
        presented = parse_qs(urlparse(url).fragment)["s"][0]
        self.assertIsNotNone(access_tokens.resolve(self.token.prefix, presented))


class PublicInvoiceAuditTests(PublicInvoiceTestCase):
    def _events(self):
        return AuditEvent.objects.filter(action_type="invoice_link.viewed")

    def test_opening_records_an_event(self):
        self._get()

        event = self._events().get()
        self.assertEqual(event.source, AuditEventSource.INVOICE_LINK)
        self.assertEqual(event.target_display, self.invoice.invoice_number)
        self.assertNotIn(self.secret, str(vars(event)))

    def test_refreshing_does_not_flood_the_log(self):
        """One entry per reading session, not one per refresh."""
        for _ in range(4):
            self._get()

        self.assertEqual(self._events().count(), 1)

    def test_a_later_visit_records_again(self):
        self._get()
        self.token.refresh_from_db()
        self.token.last_used_at = timezone.now() - access_tokens.USE_RECORD_INTERVAL * 2
        self.token.save(update_fields=["last_used_at"])

        self._get()

        self.assertEqual(self._events().count(), 2)

    def test_a_refused_link_records_nothing(self):
        self._get(secret=wrong_secret(self.secret))

        self.assertEqual(self._events().count(), 0)

    def test_failed_view_audit_rolls_back_visit_stamp(self):
        from unittest.mock import patch

        with (
            patch("invoices.views_public.record_audit_event", side_effect=RuntimeError("audit failed")),
            self.assertRaisesMessage(RuntimeError, "audit failed"),
        ):
            self._get()

        self.token.refresh_from_db()
        self.assertIsNone(self.token.last_used_at)
        self.assertEqual(self._get().status_code, 200)
        self.assertEqual(self._events().count(), 1)


class InvoiceAccessQrTests(PublicInvoiceTestCase):
    """The QR on the insights page (spec §6)."""

    def _context(self):
        from .pdf import _build_template_context

        return _build_template_context(self.invoice)

    def test_opted_in_invoice_with_consumption_gets_a_qr(self):
        ctx = self._context()

        self.assertIsNotNone(ctx["access_qr_svg"])
        self.assertIn("<svg", ctx["access_qr_svg"])

    def test_no_qr_when_the_zev_has_not_opted_in(self):
        self.zev.participant_invoice_access = False
        self.zev.save()
        self.invoice.refresh_from_db()

        self.assertIsNone(self._context()["access_qr_svg"])

    def test_no_qr_without_an_insights_page(self):
        """Same condition, not a second one that could drift.

        A fee-only invoice renders no insights page, and the link leads to
        consumption detail it does not have.
        """
        self.invoice.total_local_kwh = Decimal("0")
        self.invoice.total_grid_kwh = Decimal("0")
        self.invoice.save()

        ctx = self._context()

        self.assertIsNone(ctx["energy_summary"])
        self.assertIsNone(ctx["access_qr_svg"])

    def test_rendering_twice_reuses_one_token(self):
        """The printed QR must survive a re-render, so no second token."""
        from .models import InvoiceAccessToken

        self._context()
        self._context()

        self.assertEqual(
            InvoiceAccessToken.objects.filter(invoice=self.invoice).count(), 1
        )

    def test_a_qr_failure_does_not_lose_the_invoice(self):
        """A missing QR costs a convenience; raising would cost the document."""
        with patch("invoices.access_tokens.qr_svg", side_effect=RuntimeError("boom")):
            ctx = self._context()

        self.assertIsNone(ctx["access_qr_svg"])
        self.assertEqual(ctx["invoice"], self.invoice)


class MagicLinkTests(PublicInvoiceTestCase):
    """Tier 2: the escalation from one invoice to the whole account."""

    REQUEST_URL = "/api/v1/public/magic-link/request/"
    CONSUME_URL = "/api/v1/public/magic-link/consume/"

    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)
        self.participant.email = "anna@example.com"
        self.participant.save()

    def _request(self, prefix=None, secret=None, ip="192.0.2.1"):
        return self.client.post(
            self.REQUEST_URL,
            {"prefix": self.token.prefix if prefix is None else prefix, "s": self.secret if secret is None else secret},
            format="json", REMOTE_ADDR=ip,
        )

    def _link_token(self):
        from accounts.models import MagicLinkToken

        return MagicLinkToken.objects.filter(user__isnull=False).latest("created_at")

    def test_sends_to_the_address_on_file(self):
        from django.core import mail

        resp = self._request()

        self.assertEqual(resp.status_code, 202)
        self.assertEqual(mail.outbox[-1].to, ["anna@example.com"])
        self.assertIn(f"/signin/#token={delivered_token(self._link_token())}", mail.outbox[-1].body)

    def test_the_caller_cannot_choose_the_destination(self):
        """The trust anchor: the requester never names the address."""
        from django.core import mail

        self.client.post(
            self.REQUEST_URL,
            {"prefix": self.token.prefix, "s": self.secret, "email": "attacker@example.com"},
            format="json",
        )

        self.assertEqual(mail.outbox[-1].to, ["anna@example.com"])

    def test_a_bad_link_is_still_202(self):
        """Never a signal about which invoices or accounts exist."""
        from django.core import mail

        ok = self._request()
        bad = self._request(secret=wrong_secret(self.secret))

        self.assertEqual(bad.status_code, 202)
        self.assertEqual(bad.json(), ok.json())
        self.assertEqual(len(mail.outbox), 1, "nothing sent for the bad link")

    # Test settings disable rates, so DRF would skip get_cache_key entirely.
    @patch.object(MagicLinkRequestThrottle, "THROTTLE_RATES", {"magic_link_request": "100/hour"})
    def test_malformed_requests_are_accepted_without_issuing_or_sending_a_link(self):
        from django.core import mail

        from accounts.models import MagicLinkToken

        for case, body in malformed_link_bodies(self.token.prefix, self.secret):
            with self.subTest(case=case):
                response = self.client.post(self.REQUEST_URL, body, format="json")
                self.assertEqual(response.status_code, 202)
                self.assertEqual(response.json(), {"detail": "If the account can be reached, a link has been sent."})

        self.assertEqual(mail.outbox, [])
        self.assertFalse(MagicLinkToken.objects.exists())
        self.assertFalse(AuditEvent.objects.filter(action_type="invoice_link.magic_link_requested").exists())

    @patch.object(MagicLinkRequestThrottle, "THROTTLE_RATES", {"magic_link_request": "1/hour"})
    def test_numeric_prefix_does_not_consume_string_prefix_budget(self):
        from django.core import mail

        self.token.prefix = "1234567890123456"
        # The encrypted secret is bound to the prefix.
        self.token.secret = self.secret
        self.token.save(update_fields=["prefix", "secret_encrypted"])

        self.assertEqual(self._request(prefix=int(self.token.prefix)).status_code, 202)
        self.assertEqual(mail.outbox, [])
        self.assertEqual(self._request().status_code, 202)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(self._request().status_code, 429)

    @patch.object(InvoiceLinkThrottle, "THROTTLE_RATES", {"invoice_link": "1/hour"})
    @patch.object(MagicLinkRequestThrottle, "THROTTLE_RATES", {"magic_link_request": "1/hour"})
    def test_malformed_prefixes_count_only_against_the_ip_limit(self):
        self.assertEqual(self._request(prefix="bad").status_code, 202)
        self.assertEqual(self._request(prefix="other").status_code, 429)
        self.assertEqual(self._request(prefix="bad", ip="192.0.2.2").status_code, 202)

    @patch.object(MagicLinkRequestThrottle, "THROTTLE_RATES", {"magic_link_request": "1/hour"})
    def test_bad_secrets_count_per_prefix_across_ips(self):
        for prefix, secret in (("a" * 16, "bad"), ("b" * 16, wrong_secret(self.secret))):
            with self.subTest(prefix=prefix):
                self.assertEqual(self._request(prefix=prefix, secret=secret).status_code, 202)
                self.assertEqual(self._request(prefix=prefix, ip="192.0.2.2").status_code, 429)

    def test_a_revoked_copy_cannot_request_a_sign_in_link(self):
        from django.core import mail

        from accounts.models import MagicLinkToken

        access_tokens.revoke_active_for_invoice(self.invoice)
        access_tokens.get_or_create_for_invoice(self.invoice)

        self.assertEqual(self._request().status_code, 202)
        self.assertFalse(MagicLinkToken.objects.exists())
        self.assertFalse(mail.outbox)

    def test_a_participant_without_an_address_is_still_202(self):
        from django.core import mail

        self.participant.email = ""
        self.participant.save()

        self.assertEqual(self._request().status_code, 202)
        self.assertEqual(mail.outbox, [])

    def test_a_disabled_zev_is_still_202_but_sends_nothing(self):
        from django.core import mail

        self.zev.disabled_at = timezone.now()
        self.zev.save()

        self.assertEqual(self._request().status_code, 202)
        self.assertEqual(mail.outbox, [])

    def test_no_link_for_an_account_with_its_own_login(self):
        """The address on file is the operator's to edit, so a link sent there
        must not sign in an account that manages another ZEV."""
        from django.core import mail

        from accounts.models import MagicLinkToken
        from zev.models import Participant
        from testing.helpers import create_managed_zev

        landlord = make_user("pia_landlord", UserRole.USER)
        create_managed_zev(name="Landlord ZEV", owner=landlord, zev_type="vzev", invoice_prefix="L")
        participant = Participant.objects.get(pk=self.participant.pk)
        participant.user = landlord
        participant.save()

        self.assertEqual(self._request().status_code, 202)
        self.assertEqual(mail.outbox, [])
        self.assertFalse(MagicLinkToken.objects.filter(user=landlord).exists())

    def test_an_outstanding_link_stops_once_the_account_requires_independent_login(self):
        from testing.helpers import create_managed_zev

        self._request()
        token = self._link_token()
        token.user.set_password("IndependentPassword42!")
        token.user.save(update_fields=["password"])
        create_managed_zev(name="Own ZEV", owner=token.user, zev_type="vzev", invoice_prefix="O")

        resp = self.client.post(self.CONSUME_URL, {"token": delivered_token(token)}, format="json")

        self.assertEqual(resp.status_code, 400)
        self.assertNotIn("openzev_access", resp.cookies)

    def test_consume_issues_a_session(self):
        self._request()

        resp = self.client.post(
            self.CONSUME_URL, {"token": delivered_token(self._link_token())}, format="json"
        )

        from accounts.cookies import ACCESS_COOKIE, REFRESH_COOKIE

        self.assertEqual(resp.status_code, 200)
        self.assertIn(ACCESS_COOKIE, resp.cookies)
        self.assertIn(REFRESH_COOKIE, resp.cookies)
        event = AuditEvent.objects.get(action_type="auth.login", actor_user=self._link_token().user)
        self.assertEqual(event.metadata_json["method"], "invoice_link")
        self.assertEqual(event.source, AuditEventSource.INVOICE_LINK)
        for step in ("requested", "consumed"):
            event = AuditEvent.objects.get(action_type=f"invoice_link.magic_link_{step}")
            self.assertEqual(event.source, AuditEventSource.INVOICE_LINK, step)

    def test_consume_is_one_time(self):
        self._request()
        token = delivered_token(self._link_token())

        self.client.post(self.CONSUME_URL, {"token": token}, format="json")
        second = self.client.post(self.CONSUME_URL, {"token": token}, format="json")

        self.assertEqual(second.status_code, 400)

    def test_malformed_sign_in_tokens_are_rejected(self):
        for body in ([1], "x", {"token": [1]}, {"token": "\x00" * 43}):
            with self.subTest(body=body):
                response = self.client.post(self.CONSUME_URL, body, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json(), {"detail": "This sign-in link has expired or already been used."})

    def test_expired_link_is_rejected(self):
        self._request()
        link = self._link_token()
        deadline = link.created_at + timedelta(minutes=10)
        with patch("accounts.models.timezone.now", return_value=deadline - timedelta(microseconds=1)):
            self.assertTrue(link.is_valid())
        with patch("accounts.models.timezone.now", return_value=deadline):
            resp = self.client.post(self.CONSUME_URL, {"token": delivered_token(link)}, format="json")

        self.assertEqual(resp.status_code, 400)
        self.assertNotIn("openzev_access", resp.cookies)

    def test_a_new_request_supersedes_the_previous_link(self):
        """Two taps must not leave a spare key in the inbox."""
        self._request()
        first = delivered_token(self._link_token())
        self._request()

        resp = self.client.post(self.CONSUME_URL, {"token": first}, format="json")

        self.assertEqual(resp.status_code, 400)

    def test_the_user_is_not_trapped_in_a_password_form(self):
        """Nobody invents a password anywhere in this flow."""
        self._request()
        self.client.post(self.CONSUME_URL, {"token": delivered_token(self._link_token())}, format="json")

        self.participant.refresh_from_db()
        self.participant.user.refresh_from_db()
        self.assertFalse(self.participant.user.must_change_password)
        self.assertFalse(self.participant.user.has_usable_password())

    def test_consume_stamps_last_login(self):
        self._request()
        self.client.post(self.CONSUME_URL, {"token": delivered_token(self._link_token())}, format="json")

        self.participant.refresh_from_db()
        self.assertIsNotNone(self.participant.user.last_login)

    def test_pending_password_retires_only_when_link_authentication_completes(self):
        from accounts import magic_links
        from accounts.models import User, UserRole

        user = User.objects.create_user(
            username="legacy.participant",
            password="still-here-from-before",
            role=UserRole.USER,
            must_change_password=True,
        )
        self.participant.user = user
        self.participant.save(update_fields=["user"])

        link = magic_links.issue(user)
        self.assertEqual(magic_links.consume(link.token).pk, user.pk)
        user.refresh_from_db()
        self.assertTrue(user.check_password("still-here-from-before"))
        self.assertTrue(user.must_change_password)

        link = magic_links.issue(user)
        self.assertEqual(self.client.post(self.CONSUME_URL, {"token": link.token}, format="json").status_code, 200)
        user.refresh_from_db()
        self.assertFalse(user.has_usable_password())
        self.assertFalse(user.must_change_password)


class MagicLinkTemplateTests(PublicInvoiceTestCase):
    """What the sign-in mail does when an operator's edit cannot be rendered.

    The whole mail exists to carry one URL, so the failure that matters is not
    odd wording — it is a body that reaches the participant with the literal
    text ``{link_url}`` in it and no way to sign in.
    """

    REQUEST_URL = MagicLinkTests.REQUEST_URL

    def setUp(self):
        super().setUp()
        self.participant.email = "anna@example.com"
        self.participant.save()

    def _request(self):
        return self.client.post(
            self.REQUEST_URL,
            {"prefix": self.token.prefix, "s": self.secret},
            format="json",
        )

    def _sent(self):
        from django.core import mail

        return mail.outbox[-1]

    def _customise(self, *, subject="Sign in", body):
        from .models import EmailTemplate

        EmailTemplate.objects.create(
            template_key="participant_magic_link", subject=subject, body=body,
        )

    def test_the_default_is_sent_in_the_zevs_invoice_language(self):
        """The mail lands seconds after a document written in this language."""
        from .field_catalog import build_sample_magic_link_email_context

        self.zev.invoice_language = "it"
        self.zev.save()

        self._request()

        self.assertIn("link di accesso", self._sent().subject)
        self.assertIn("Buongiorno", self._sent().body)
        self.assertIn("10 minuti", self._sent().body)
        self.assertEqual(build_sample_magic_link_email_context()["valid_minutes"], 10)

    def test_each_shipped_language_carries_the_link_placeholder(self):
        """A translation that drops {link_url} would send an unusable mail."""
        from .models import MAGIC_LINK_EMAIL_DEFAULTS_BY_LANGUAGE

        for lang, texts in MAGIC_LINK_EMAIL_DEFAULTS_BY_LANGUAGE.items():
            with self.subTest(lang=lang):
                self.assertIn("{link_url}", texts["body"])
                self.assertIn("{valid_minutes}", texts["body"])

    def test_every_invoice_language_has_a_translation(self):
        """A ZEV language with no mail would silently fall back to English."""
        from zev.models import Zev
        from .models import MAGIC_LINK_EMAIL_DEFAULTS_BY_LANGUAGE

        offered = {code for code, _label in Zev._meta.get_field("invoice_language").choices}

        self.assertEqual(offered, set(MAGIC_LINK_EMAIL_DEFAULTS_BY_LANGUAGE))

    def test_an_unknown_language_falls_back_rather_than_failing(self):
        self.zev.invoice_language = "rm"
        self.zev.save()

        self._request()

        self.assertIn("/signin/", self._sent().body)

    def test_a_custom_template_replaces_every_language(self):
        """One row per key: customising opts out of translation, by design."""
        self.zev.invoice_language = "it"
        self.zev.save()
        self._customise(subject="Custom", body="Sign in at {link_url}")

        self._request()

        self.assertEqual(self._sent().subject, "Custom")
        self.assertNotIn("Buongiorno", self._sent().body)

    def test_a_broken_custom_template_falls_back_in_the_right_language(self):
        self.zev.invoice_language = "de"
        self.zev.save()
        self._customise(body="Hello {invoice_number} {link_url}")

        self._request()

        self.assertIn("Guten Tag", self._sent().body)
        self.assertIn("/signin/", self._sent().body)

    def test_a_customised_template_is_used(self):
        self._customise(
            subject="{participant_name}|{zev_name}|{link_url}|{valid_minutes}",
            body="{participant_name}|{zev_name}|{link_url}|{valid_minutes}",
        )

        self._request()

        for message in (self._sent().subject, self._sent().body):
            participant_name, zev_name, link_url, valid_minutes = message.split("|")
            self.assertEqual(participant_name, self.participant.full_name)
            self.assertEqual(zev_name, self.zev.name)
            self.assertIn("/signin/#token=", link_url)
            self.assertEqual(valid_minutes, "10")

    def test_an_unknown_placeholder_still_sends_a_usable_link(self):
        """The regression this class exists for: never a body reading `{link_url}`."""
        self._customise(body="Hello {invoice_number}, sign in at {link_url}")

        self._request()

        body = self._sent().body
        self.assertNotIn("{link_url}", body)
        self.assertIn("/signin/", body)

    def test_attribute_traversal_falls_back_rather_than_rendering(self):
        self._customise(body="Hello {zev_name.__class__}")

        self._request()

        self.assertNotIn("<class", self._sent().body)
        self.assertIn("/signin/", self._sent().body)

    def test_malformed_braces_fall_back_rather_than_raising(self):
        """`str.format` raises ValueError here, not KeyError."""
        self._customise(body="Sign in at {link_url} {")

        self._request()

        self.assertIn("/signin/", self._sent().body)

    def test_a_positional_field_falls_back(self):
        """`{0}` raises IndexError against a keyword-only context."""
        self._customise(body="Sign in at {0}")

        self._request()

        self.assertIn("/signin/", self._sent().body)

    def test_a_broken_subject_does_not_break_the_body(self):
        """Each half falls back on its own; a bad subject must not cost the link."""
        self._customise(subject="Re: {nope}", body="Sign in at {link_url}")

        self._request()

        self.assertIn("/signin/", self._sent().body)
        self.assertTrue(self._sent().subject)


class PublicInvoiceChartsTests(PublicInvoiceTestCase):
    """The three figures from the invoice's insights page (spec §9)."""

    def setUp(self):
        super().setUp()
        cache.clear()

    def _charts(self, secret=None, headers=None):
        return self.client.get(
            PUBLIC_CHARTS_URL.format(prefix=self.token.prefix),
            HTTP_AUTHORIZATION=f"Bearer {self.secret if secret is None else secret}",
            **(headers or {}),
        )

    def test_returns_the_charts_in_the_invoice_order(self):
        """Whatever renders, renders in the order the insights page prints.

        This ZEV has no meter readings, so only the energy chart is buildable —
        the profile and the flow diagram need consumption to describe. A chart
        that cannot be drawn is omitted rather than sent as a null the page
        would have to filter.
        """
        keys = [c["key"] for c in self._charts().json()["charts"]]

        self.assertEqual(keys, [k for k in ("energy", "hourly", "flow") if k in keys])
        self.assertIn("energy", keys)

    def test_the_hourly_chart_reuses_the_totals_of_the_period(self):
        meter = MeteringPoint.objects.create(zev=self.zev, meter_id="CH-CHARTS-1")
        MeteringPointAssignment.objects.create(
            metering_point=meter, participant=self.participant, valid_from=self.invoice.period_start,
        )
        MeterReading.objects.create(
            metering_point=meter, timestamp=datetime(2026, 1, 5, 12, 0, tzinfo=dt_timezone.utc),
            energy_kwh=Decimal("1.5"), direction=ReadingDirection.IN,
        )

        with CaptureQueriesContext(connection) as ctx:
            keys = [c["key"] for c in self._charts().json()["charts"]]

        self.assertIn("hourly", keys)
        totals = [q["sql"] for q in ctx.captured_queries if "GROUP BY" in q["sql"] and '"total_kwh"' in q["sql"]]
        self.assertTrue(totals)
        self.assertEqual(len(totals), len(set(totals)), "the community totals were read twice")

    def test_each_chart_carries_its_heading_and_description(self):
        charts = self._charts().json()["charts"]

        self.assertTrue(charts, "expected at least one chart to build")
        for chart in charts:
            self.assertTrue(chart["title"], chart["key"])
            self.assertTrue(chart["description"], chart["key"])
            self.assertIn("<svg", chart["svg"])

    def test_headings_use_the_invoice_language_not_the_viewer_s(self):
        """A German diagram under an English heading would read as a bug.

        The chart's own labels are rendered in ``zev.invoice_language``, so the
        text around it has to come from the same place rather than from the
        browser's locale.
        """
        from .pdf_translations import INVOICE_TRANSLATIONS

        self.zev.invoice_language = "fr"
        self.zev.save()

        body = self._charts(headers={"HTTP_ACCEPT_LANGUAGE": "en"}).json()

        self.assertEqual(body["title"], INVOICE_TRANSLATIONS["fr"]["insights_page_title"])
        self.assertEqual(
            body["charts"][0]["title"], INVOICE_TRANSLATIONS["fr"]["chart_title"]
        )

    def test_a_bad_link_gets_nothing(self):
        self.assertEqual(self._charts(secret=wrong_secret(self.secret)).status_code, 404)

    def test_revoked_copy_cannot_read_cached_charts(self):
        self.assertEqual(self._charts().status_code, 200)
        access_tokens.revoke_active_for_invoice(self.invoice)
        self.assertEqual(self._charts().status_code, 404)

    def test_zev_not_opted_in_gets_nothing(self):
        self.zev.participant_invoice_access = False
        self.zev.save()

        self.assertEqual(self._charts().status_code, 404)

    def test_the_second_request_is_served_from_cache(self):
        """An unauthenticated caller must not be able to make the server redo
        a full period's allocation work per request."""
        self._charts()
        with patch(
            "invoices.views_public.build_invoice_pdf_period_context"
        ) as build:
            self._charts()

        build.assert_not_called()

    def test_regenerating_the_invoice_invalidates_the_cache(self):
        """The cache key carries updated_at, so a re-rendered invoice cannot
        keep serving the previous period's picture."""
        from invoices.views_public import _chart_cache_key

        before = _chart_cache_key(self.invoice)
        self.invoice.save()
        self.invoice.refresh_from_db()

        self.assertNotEqual(before, _chart_cache_key(self.invoice))

    def test_a_chart_failure_does_not_fail_the_page(self):
        with patch(
            "invoices.views_public.build_invoice_pdf_period_context",
            side_effect=RuntimeError("boom"),
        ):
            resp = self._charts()

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["charts"], [])

    def test_a_hostile_participant_name_cannot_inject_markup(self):
        """The page injects this SVG with dangerouslySetInnerHTML.

        Producer and consumer nodes are labelled with ``participant_name``,
        which an operator types. Everything reaching the SVG goes through
        ``pdf_charts._esc``; this asserts it, because the cost of being wrong
        is script execution on a page served without a session.
        """
        self.participant.first_name = '<script>alert("x")</script>'
        self.participant.save()

        body = self._charts().content.decode()

        self.assertNotIn("<script>", body)
        self.assertNotIn("</script>", body)

    def test_the_cache_key_is_versioned_by_payload_shape(self):
        """A deploy that restructures this response must not serve the old one.

        Keying only on the invoice meant a shape change kept the previous
        payload alive for an hour, to a frontend already expecting the new one.
        The page crashed on a key that was no longer there.
        """
        from invoices.views_public import _CHART_PAYLOAD_VERSION, _chart_cache_key

        self.assertIn(f":v{_CHART_PAYLOAD_VERSION}:", _chart_cache_key(self.invoice))

    def test_every_response_carries_the_charts_key(self):
        """Including the failure path, which the page renders without checking."""
        ok = self._charts().json()
        with patch(
            "invoices.views_public.build_invoice_pdf_period_context",
            side_effect=RuntimeError("boom"),
        ):
            failed = self._charts().json()

        for payload in (ok, failed):
            self.assertIn("charts", payload)
            self.assertIsInstance(payload["charts"], list)


class RevokeAccessLinkTests(PublicInvoiceTestCase):
    """The operator's only control over a printed link (spec §3, §8).

    The token has no expiry, so if these tests pass and the endpoint is still
    unreachable from the UI, the feature has a security control on paper only —
    which is exactly the state this suite was written to end.
    """

    def _post_revoke(self, invoice=None):
        return self.client.post(REVOKE_URL.format(pk=(invoice or self.invoice).pk))

    def test_owner_revokes_and_the_printed_link_dies(self):
        self.client.force_authenticate(self.owner)

        resp = self._post_revoke()

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self._get().status_code, 404, "the printed link is dead")

    def test_revoking_leaves_the_response_showing_no_active_link(self):
        self.client.force_authenticate(self.owner)

        resp = self._post_revoke()

        self.assertIsNone(resp.data["access_link"])

    def test_only_a_successful_response_loads_invoice_items_once(self):
        self.client.force_authenticate(self.owner)
        for expected_status, reads in ((200, 1), (404, 0)):
            with CaptureQueriesContext(connection) as queries:
                response = self._post_revoke()
            self.assertEqual(response.status_code, expected_status)
            self.assertEqual(sum('FROM "invoices_invoiceitem"' in q["sql"] for q in queries), reads)

    def test_a_second_revoke_is_404_rather_than_a_silent_no_op(self):
        """Nothing was revoked, so the operator must not be told it was."""
        self.client.force_authenticate(self.owner)
        self._post_revoke()

        self.assertEqual(self._post_revoke().status_code, 404)
        self.assertEqual(AuditEvent.objects.filter(action_type="invoice_link.revoked").count(), 1)

    def test_revoking_touches_no_other_invoice(self):
        other = make_invoice(self.zev, self.participant, InvoiceStatus.SENT)
        other_token = access_tokens.get_or_create_for_invoice(other)
        self.client.force_authenticate(self.owner)

        self._post_revoke()

        other_token.refresh_from_db()
        self.assertIsNone(other_token.revoked_at)

    def test_revoking_while_opted_out_survives_reenabling_access(self):
        self.zev.participant_invoice_access = False
        self.zev.save()
        self.client.force_authenticate(self.owner)
        self.assertEqual(self._post_revoke().status_code, 200)

        self.zev.participant_invoice_access = True
        self.zev.save()
        self.assertEqual(self._get().status_code, 404)

    def test_late_render_cannot_overwrite_the_reissued_qr(self):
        from unittest.mock import patch

        from .models import Invoice
        from .pdf import save_invoice_pdf

        self.client.force_authenticate(self.owner)
        rendered = []

        def render(invoice, **kwargs):
            link = access_tokens.get_or_create_for_invoice(invoice)
            rendered.append(link)
            if len(rendered) == 1:
                # A new render finishes while the first is still converting
                # the old QR into PDF bytes.
                self.assertEqual(self._post_revoke().status_code, 200)
                save_invoice_pdf(Invoice.objects.get(pk=invoice.pk))
            return b"%PDF-1.7 " + link.prefix.encode()

        with patch("invoices.pdf.generate_pdf", side_effect=render):
            save_invoice_pdf(self.invoice)

        self.invoice.refresh_from_db()
        current = self.invoice.access_tokens.get(revoked_at__isnull=True)
        self.assertEqual(rendered, [self.token, current, current])
        self.assertEqual(self.invoice.pdf_file.read(), b"%PDF-1.7 " + current.prefix.encode())
        self.assertEqual(self._get().status_code, 404)

    def test_the_next_render_mints_a_fresh_link(self):
        from .pdf import _build_template_context

        self.client.force_authenticate(self.owner)
        self.assertEqual(self._post_revoke().status_code, 200)

        rendered = _build_template_context(self.invoice)

        fresh = self.invoice.access_tokens.get(revoked_at__isnull=True)
        self.assertEqual(rendered["access_qr_svg"], access_tokens.qr_svg(fresh))
        self.assertNotEqual(fresh.prefix, self.token.prefix)
        self.assertEqual(self._get(fresh.prefix, fresh.secret).status_code, 200)
        self.assertEqual(self._get().status_code, 404)

    def test_revocation_preserves_the_stored_pdf_and_participant_inbox_copy(self):
        from django.core.files.base import ContentFile

        from inbox.producers import deliver_invoice_document

        participant_user = make_user("invoice_recipient")
        self.participant.user = participant_user
        self.participant.save(update_fields=["user"])
        delivered = b"%PDF-1.7 sent\n"
        current = b"%PDF-1.7 current\n"
        document, _ = deliver_invoice_document(self.invoice, delivered)
        self.invoice.pdf_file.save("current.pdf", ContentFile(current))
        self.assertEqual(b"".join(self._get(url=PUBLIC_PDF_URL).streaming_content), delivered)

        manager = APIClient()
        manager.force_authenticate(self.owner)
        self.assertEqual(manager.post(REVOKE_URL.format(pk=self.invoice.pk)).status_code, 200)
        self.assertEqual(self._get(url=PUBLIC_PDF_URL).status_code, 404)
        stored = manager.get(f"/api/v1/invoices/invoices/{self.invoice.pk}/pdf/")
        self.assertEqual(b"".join(stored.streaming_content), current)
        recipient = APIClient()
        recipient.force_authenticate(participant_user)
        inbox = recipient.get(f"/api/v1/inbox/documents/{document.pk}/file/")
        self.assertEqual(b"".join(inbox.streaming_content), delivered)

        fresh = access_tokens.get_or_create_for_invoice(self.invoice)
        replacement = self._get(fresh.prefix, fresh.secret, url=PUBLIC_PDF_URL)
        self.assertEqual(b"".join(replacement.streaming_content), delivered)
        self.assertEqual(self._get(url=PUBLIC_PDF_URL).status_code, 404)

    def test_revoking_records_an_audit_event_naming_the_token(self):
        self.client.force_authenticate(self.owner)

        self._post_revoke()

        event = AuditEvent.objects.get(action_type="invoice_link.revoked")
        self.assertEqual(event.target_id, str(self.invoice.pk))
        self.assertEqual(event.actor_user, self.owner)
        self.assertEqual(event.zev, self.zev)
        self.assertEqual(event.metadata_json, {"token_prefix": self.token.prefix})
        self.assertNotIn(self.secret, event.summary)

    def test_failed_audit_rolls_back_revocation(self):
        from unittest.mock import patch

        self.client.force_authenticate(self.owner)
        with (
            patch("invoices.views.record_audit_event", side_effect=RuntimeError("audit failed")),
            self.assertRaisesMessage(RuntimeError, "audit failed"),
        ):
            self._post_revoke()

        self.assertEqual(self._get().status_code, 200)
        self.assertFalse(AuditEvent.objects.filter(action_type="invoice_link.revoked").exists())

    def test_a_viewer_cannot_revoke(self):
        viewer = make_user("revoke_viewer")
        ZevAccessGrant.objects.create(zev=self.zev, user=viewer, role=ZevAccessRole.VIEWER)
        self.client.force_authenticate(viewer)

        self.assertEqual(self._post_revoke().status_code, 403)
        self.assertEqual(self._get().status_code, 200)
        self.assertFalse(AuditEvent.objects.filter(action_type="invoice_link.revoked").exists())

    def test_a_participant_cannot_revoke(self):
        participant_user = make_user("revoke_participant", UserRole.USER)
        self.participant.user = participant_user
        self.participant.save(update_fields=["user"])
        self.client.force_authenticate(participant_user)

        self.assertEqual(self._post_revoke().status_code, 403)
        self.assertEqual(self._get().status_code, 200)
        self.assertFalse(AuditEvent.objects.filter(action_type="invoice_link.revoked").exists())

    def test_another_owner_cannot_revoke(self):
        stranger = make_user("revoke_stranger", UserRole.USER)
        make_zev(stranger, name="Stranger ZEV")
        self.client.force_authenticate(stranger)

        self.assertEqual(self._post_revoke().status_code, 404)
        self.token.refresh_from_db()
        self.assertIsNone(self.token.revoked_at)

    def test_anonymous_cannot_revoke(self):
        self.assertIn(self._post_revoke().status_code, (401, 403))


class InvoiceAccessLinkSerializerTests(PublicInvoiceTestCase):
    """What the invoice detail payload says about the printed link."""

    def test_detail_reports_the_active_link_without_the_secret(self):
        self.client.force_authenticate(self.owner)

        resp = self.client.get(DETAIL_URL.format(pk=self.invoice.pk))

        link = resp.data["access_link"]
        self.assertEqual(link["prefix"], self.token.prefix)
        self.assertNotIn("secret", link)
        # The secret must not reach the payload under any key.
        self.assertNotIn(self.secret, str(resp.data))

    def test_an_unopened_link_reports_no_last_use(self):
        self.client.force_authenticate(self.owner)

        resp = self.client.get(DETAIL_URL.format(pk=self.invoice.pk))

        self.assertIsNone(resp.data["access_link"]["last_used_at"])

    def test_opening_the_link_shows_up_on_the_invoice(self):
        """The operator's answer to "did they ever look at it?"."""
        self._get()
        self.client.force_authenticate(self.owner)

        resp = self.client.get(DETAIL_URL.format(pk=self.invoice.pk))

        self.assertIsNotNone(resp.data["access_link"]["last_used_at"])

    def test_an_invoice_with_no_token_reports_none(self):
        untouched = make_invoice(self.zev, self.participant, InvoiceStatus.DRAFT)
        self.client.force_authenticate(self.owner)

        resp = self.client.get(DETAIL_URL.format(pk=untouched.pk))

        self.assertIsNone(resp.data["access_link"])


class ParticipantInvoiceAccessDefaultTests(TestCase):
    """Nobody is opted in by an upgrade (spec acceptance criterion 8).

    The flag changes a document participants receive and exposes figures
    without a login. An operator turns that on deliberately; inheriting it from
    a migration would be the one way this feature does harm on its own.
    """

    def test_a_new_zev_is_not_opted_in(self):
        owner = make_user("default_owner", UserRole.USER)

        self.assertFalse(make_zev(owner, "Fresh ZEV").participant_invoice_access)

    def test_the_field_default_is_off(self):
        from zev.models import Zev

        self.assertIs(Zev._meta.get_field("participant_invoice_access").default, False)
