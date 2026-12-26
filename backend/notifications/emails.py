"""Opt-in mail for metering gaps. Text and logs never name people, meters or addresses."""

from datetime import date
import logging
from urllib.parse import urlencode

from django.conf import settings
from django.core.mail import EmailMessage

from accounts.models import AppSettings
from config.logging import Event
from invoices.dates import format_date_value

from .metering import email_key
from .models import MeteringAlertState
from .visibility import visible_to

logger = logging.getLogger(__name__)

_COPY = {
    "de": (
        "Fehlende Messtage",
        "Zwischen {period_start} und {period_end} fehlen Messwerte für ganze Tage. "
        "Betroffene Messpunkte: {affected_points}. Fehlende Tage insgesamt: {missing_days}.\n\n"
        "Prüfen Sie den aktuellen Stand unter Datenqualität. Dort können Sie diese E-Mails abbestellen.",
    ),
    "fr": (
        "Journées sans relevé",
        "Du {period_start} au {period_end}, il manque des relevés pour des journées entières. "
        "Points de mesure concernés\u00a0: {affected_points}. Journées sans relevé, tous points confondus\u00a0: {missing_days}.\n\n"
        "Ouvrez «\u00a0Qualité des données\u00a0» pour vérifier les relevés ou désactiver ces e-mails.",
    ),
    "it": (
        "Giorni senza letture",
        "Tra il {period_start} e il {period_end} mancano le letture di giorni interi. "
        "Punti di misura interessati: {affected_points}. "
        "Giorni senza letture, sommati per punto di misura: {missing_days}.\n\n"
        "Apra Qualità dei dati per controllare le letture aggiornate o disattivare questi avvisi per e-mail.",
    ),
    "en": (
        "Missing metering days",
        "Readings are missing for whole days between {period_start} and {period_end}. "
        "Points affected: {affected_points}. Missing days in total: {missing_days}.\n\n"
        "Open Data Quality to check current readings or turn off these emails.",
    ),
}


def deliver_metering_alert(state_id, notification_id, created_at):
    """Best effort, after commit only. Never retry an uncertain SMTP outcome."""
    fields = {}
    try:
        state = MeteringAlertState.objects.select_related("recipient", "zev").filter(pk=state_id).first()
        if not state or not state.gaps or not state.email_key:
            return
        fields["zev_id"] = state.zev_id
        user = state.recipient
        if not user.is_active or state.email_key != email_key(user):
            return
        row = visible_to(user).filter(pk=notification_id, zev=state.zev, created_at=created_at).first()
        if not row:
            return
        start, end = row.payload["period_start"], row.payload["period_end"]
        query = urlencode({"zev": state.zev_id, "period_start": start, "period_end": end})
        pattern = AppSettings.load().date_format_short
        subject, message = _COPY.get(state.zev.invoice_language, _COPY["de"])
        body = message.format(**{
            **row.payload,
            "period_start": format_date_value(date.fromisoformat(start), pattern),
            "period_end": format_date_value(date.fromisoformat(end), pattern),
        })
        email = EmailMessage(
            subject=f"[openZEV] {subject}",
            body=f"{body}\n\n{settings.FRONTEND_URL.rstrip('/')}/metering/quality?{query}\n",
            to=[user.email],
        )
        if email.send() != 1:
            logger.error(Event.METERING_MAIL_FAILED, extra=fields)
    except Exception as error:
        logger.error(Event.METERING_MAIL_FAILED, extra={**fields, "exception_class": type(error)})
