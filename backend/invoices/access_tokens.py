"""Mint and resolve the bearer token printed on an invoice.

Each token resolves to one invoice. Keep the secret out of logs, including
request URLs. See ``docs/specs/2026-09-participant-invoice-access.md`` §9.
"""
import hmac
import secrets
from datetime import timedelta
from urllib.parse import quote

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from accounts import public_links
from zev.locks import lock_zev_key_share
from zev.models import Participant

from .models import InvoiceAccessToken

PREFIX_BYTES = 8
SECRET_BYTES = 32

# A reader refreshing the page should not write a row per refresh, and the
# audit log should not fill with one person reading their bill.
USE_RECORD_INTERVAL = timedelta(hours=1)


def generate() -> tuple[str, str]:
    """Return ``(prefix, secret)``."""
    return secrets.token_hex(PREFIX_BYTES), secrets.token_urlsafe(SECRET_BYTES)


def _lock_participant(invoice) -> Participant | None:
    """Serialize QR changes even when the invoice has no token yet."""
    # Follow restore's parent-first order. Clear the party join and ordering
    # so only the participant is locked. Allow credit notes to check their FK.
    lock_zev_key_share(invoice.zev_id)
    return (
        Participant.objects.select_related(None)
        .select_for_update(no_key=True)
        .filter(pk=invoice.participant_id)
        .only("anonymized_at")
        .order_by("pk")
        .first()
    )


@transaction.atomic
def get_or_create_for_invoice(invoice) -> InvoiceAccessToken:
    """Reuse the printed link or mint one if none remains.

    A render can predate anonymisation, so check the locked participant.
    """
    participant = _lock_participant(invoice)
    if participant is None or participant.anonymized_at is not None:
        raise ValueError("An anonymised participant cannot receive an invoice access link.")
    existing = invoice.access_tokens.filter(revoked_at__isnull=True).first()
    if existing is not None:
        return existing

    prefix, secret = generate()
    return InvoiceAccessToken.objects.create(
        invoice=invoice, prefix=prefix, secret=secret,
    )


def public_url(token: InvoiceAccessToken) -> str:
    """The URL printed as a QR on the invoice.

    Built from ``FRONTEND_URL`` because it is a page a person opens, not an
    endpoint a script calls — the SPA route resolves the token through the API
    itself.
    """
    base = settings.FRONTEND_URL.rstrip("/")
    return f"{base}/i/{token.prefix}?s={quote(token.secret, safe='')}"


def resolve(prefix: object, secret: object) -> InvoiceAccessToken | None:
    """The active token for ``prefix`` whose secret matches, else ``None``.

    Return the same result for invalid credentials, disabled access and
    anonymised participants. The public views keep those cases indistinguishable
    within each endpoint (404 for reads, 202 for sign-in link requests).
    """
    if not public_links.valid_prefix(prefix) or not public_links.valid_secret(secret):
        return None

    token = (
        InvoiceAccessToken.objects
        .select_related("invoice__zev", "invoice__participant")
        .filter(prefix=prefix, revoked_at__isnull=True, invoice__participant__anonymized_at__isnull=True)
        .first()
    )
    if token is None or not public_links.valid_secret(token.secret):
        return None
    if not hmac.compare_digest(token.secret, secret):
        return None
    if not token.invoice.zev.participant_invoice_access:
        return None
    if token.invoice.zev.disabled_at is not None:
        return None
    return token


def note_use(token: InvoiceAccessToken) -> bool | None:
    """Return whether to audit this visit, or None if revocation won the lock.

    The caller holds the transaction through the audit insert. As with
    revocation, take the ZEV key before the token row for restore safety.
    """
    now = timezone.now()
    if token.last_used_at is not None and now - token.last_used_at < USE_RECORD_INTERVAL:
        return False

    lock_zev_key_share(token.invoice.zev_id)
    current = (
        InvoiceAccessToken.objects.select_for_update()
        .filter(pk=token.pk, revoked_at__isnull=True).only("last_used_at").first()
    )
    if current is None:
        return None
    if current.last_used_at != token.last_used_at:
        return False  # A concurrent reader already recorded the visit.
    token.last_used_at = now
    token.save(update_fields=["last_used_at"])
    return True


@transaction.atomic
def revoke_active_for_invoice(invoice) -> str | None:
    """Disable every printed copy and return the newest live prefix for audit."""
    if _lock_participant(invoice) is None:
        return None
    active = invoice.access_tokens.filter(revoked_at__isnull=True)
    prefix = active.select_for_update().values_list("prefix", flat=True).first()
    if prefix is None:
        return None
    active.update(revoked_at=timezone.now())
    return prefix


def qr_svg(token: InvoiceAccessToken) -> str:
    """An inline SVG QR for :func:`public_url`, sized for the insights page.

    Inline rather than a data: URI so it scales crisply in print and carries no
    raster weight, matching how the QR-Rechnung reaches the same document.
    """
    import io

    import qrcode
    import qrcode.image.svg

    img = qrcode.make(
        public_url(token),
        image_factory=qrcode.image.svg.SvgPathImage,
        # M tolerates ~15% damage, which is what a folded and posted invoice
        # actually suffers. H would cost density for a link that is reprinted
        # rather than irreplaceable.
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=2,
    )
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode("utf-8")
