"""Map each model to a backup section and scope (ADR 0023).

The writer discovers serializable columns at runtime and preserves primary
keys. Coverage tests require each installed model to be listed here or
documented in ``EXCLUDED_MODELS``.

Django many-to-many fields are skipped. openZEV uses platform roles, ZEV
grants and party and participant links for access. It does not use
``User.groups`` or ``User.user_permissions``, whose target IDs vary by instance.
For relationships that must survive restore, register the join model
explicitly, as for ``Charge_participants``.

Order sections by dependency where possible. Restore checks foreign keys
after loading all sections, including references to later rows.
"""

from __future__ import annotations

from dataclasses import dataclass

# ── instance scope ───────────────────────────────────────────────────────────

# (section name, model labels). Each section is one ``instance/<name>.jsonl``.
INSTANCE_SECTIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("app_settings", ("accounts.AppSettings", "accounts.FeatureFlag", "accounts.VatRate")),
    ("oauth_providers", ("accounts.OAuthProvider",)),
    ("templates", ("invoices.PdfTemplate", "invoices.EmailTemplate")),
    ("dynamic_sources", ("tariffs.DynamicTariffSource",)),
    ("dynamic_prices", ("tariffs.DynamicPricePoint",)),
    (
        "accounts",
        (
            "accounts.User",
            "accounts.ApiKey",
            "accounts.TotpDevice",
            "accounts.MfaRecoveryCode",
            "accounts.WebAuthnCredential",
            "accounts.SocialAccount",
            "zev.Team",
            "zev.TeamMembership",
        ),
    ),
)

# Rows whose ZEV foreign key is null: they survive a ZEV's deletion on purpose
# (``ContractIssue`` is documented as an immutable archive; audit events keep
# the trail of a ZEV that no longer exists), so they belong to the instance,
# not to any one community.
UNSCOPED_SECTIONS: tuple[tuple[str, str], ...] = (
    ("unscoped_audit_events", "audit.AuditEvent"),
    ("unscoped_contract_issues", "invoices.ContractIssue"),
    ("unscoped_import_logs", "metering.ImportLog"),
)

# ── ZEV scope ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class ZevPart:
    """One model's rows within a ZEV section.

    ``lookup`` is the ORM path from the model to its ZEV, so the queryset is
    ``Model.objects.filter(**{lookup: zev.pk})``. ``order`` is the write order:
    a deterministic order makes archives reproducible and lets a large table be
    read by an index.
    """

    label: str
    lookup: str
    order: tuple[str, ...] = ("pk",)


# Each section is stored in ``zevs/<id>/<name>.jsonl``.
ZEV_SECTIONS: tuple[tuple[str, tuple[ZevPart, ...]], ...] = (
    ("zev", (ZevPart("zev.Zev", "pk"),)),
    ("access_grants", (ZevPart("zev.TeamAccessOffer", "zev"), ZevPart("zev.ZevAccessGrant", "zev"))),
    (
        "participants",
        (
            # Parties first: every participant points at one (ADR 0028).
            ZevPart("zev.Party", "zev"),
            ZevPart("zev.Participant", "zev"),
            ZevPart("zev.ParticipantOnboardingToken", "participant__zev"),
            ZevPart("zev.ZevPartyRole", "zev"),
        ),
    ),
    (
        "metering_points",
        (
            # Load buildings before meters. Earlier landowner roles can refer
            # to buildings because restore checks constraints after loading.
            ZevPart("zev.Building", "zev"),
            ZevPart("zev.MeteringPoint", "zev"),
            ZevPart("zev.PvPlane", "metering_point__zev"),
            ZevPart("zev.MeteringPointAssignment", "metering_point__zev"),
            ZevPart("metering.BoundaryMeter", "zev"),
            ZevPart("metering.ReconciliationProfile", "metering_point__zev"),
        ),
    ),
    (
        "tariffs",
        (
            ZevPart("tariffs.Tariff", "zev"),
            ZevPart("tariffs.TariffPeriod", "tariff__zev"),
        ),
    ),
    (
        "charges",
        (
            ZevPart("invoices.Charge", "zev"),
            # The join rows determine which participants bear each charge.
            ZevPart("invoices.Charge_participants", "charge__zev"),
        ),
    ),
    (
        "readings",
        (
            ZevPart("metering.MeterReading", "metering_point__zev", ("metering_point_id", "timestamp", "direction")),
            ZevPart("metering.BoundaryReading", "meter__zev", ("meter_id", "timestamp", "pk")),
            # Preserve held SDAT observations for later corrections.
            ZevPart(
                "metering.QuarantinedReading",
                "metering_point__zev",
                ("metering_point_id", "timestamp", "direction"),
            ),
        ),
    ),
    (
        # Sources before readings: every reading points at one. The credential
        # travels as ciphertext only (ADR 0031).
        "supplementary",
        (
            ZevPart("metering.SupplementarySource", "zev"),
            ZevPart("metering.SupplementaryReading", "metering_point__zev", ("metering_point_id", "timestamp")),
        ),
    ),
    # Restoring the hash and revoked_at can reactivate a token revoked after the backup.
    ("analytics", (ZevPart("analytics.AnalyticsToken", "zev"),)),
    ("import_logs", (ZevPart("metering.ImportLog", "zev"),)),
    (
        "invoices",
        (
            ZevPart("invoices.Invoice", "zev"),
            ZevPart("invoices.InvoiceItem", "invoice__zev"),
            # Bank transactions before the payments booked from them. Their keys keep a bank
            # file from being booked twice after a restore.
            ZevPart("invoices.BankImport", "zev"),
            ZevPart("invoices.ItemisedBankEntry", "zev"),
            ZevPart("invoices.BankPaymentReference", "zev"),
            ZevPart("invoices.BankTransaction", "zev"),
            ZevPart("invoices.Payment", "invoice__zev"),
            ZevPart("invoices.Credit", "zev"),
            ZevPart("invoices.CreditApplication", "credit__zev"),
            ZevPart("invoices.InvoiceDynamicSourceEvidence", "invoice__zev"),
            ZevPart("invoices.InvoiceAccessToken", "invoice__zev"),
            ZevPart("invoices.EmailLog", "invoice__zev"),
            ZevPart("invoices.InvoiceReadingImpact", "invoice__zev"),
        ),
    ),
    ("contract_issues", (ZevPart("invoices.ContractIssue", "zev"),)),
    # After invoices, contracts and participants: a row points at each. Its files
    # travel as media; a contract row has none, its bytes are in the issue.
    ("delivered_documents", (ZevPart("inbox.DeliveredDocument", "zev"),)),
    ("audit_events", (ZevPart("audit.AuditEvent", "zev"),)),
)

# Each (model, field, ZEV lookup) identifies files to copy alongside
# the database rows. Coverage tests flag unlisted FileFields.
MEDIA_FIELDS: tuple[tuple[str, str, str], ...] = (
    ("invoices.Invoice", "pdf_file", "zev"),
    ("invoices.Credit", "pdf_file", "zev"),
    ("inbox.DeliveredDocument", "file", "zev"),
)

# ── deliberately not backed up ───────────────────────────────────────────────

EXCLUDED_MODELS: dict[str, str] = {
    **{f"metering.Sdat{name}": "private transport custody and authority must not replay after restore"
       for name in ("Route", "Mandate", "ReceiptProof", "Intake", "Chunk", "Delivery")},
    "tariffs.PriceFeedToken": "reissue after restore to avoid reactivating a revoked external credential",
    # Short-lived credentials and flow state: restoring a stale one is worse
    # than not having it.
    "accounts.EmailVerificationToken": "short-lived; a restored token would be stale or replayable",
    "accounts.MagicLinkToken": "short-lived; a restored token would be stale or replayable",
    "accounts.OAuthState": "in-flight login state, valid for minutes",
    "accounts.OAuthExchangeCode": "one-time login code, valid for minutes",
    "metering.CsvConfirmation": "local retry receipt for a 30-minute preview",
    # Operational records about artifacts that do not travel.
    # Consent, identity and credential stay where the admin gave them: a restored
    # copy must opt in again, and an old archive cannot undo a withdrawal.
    "installation_reporting.ReportingState": "consent and identity must not travel or be rewound by a restore",
    "exports.ExportJob": "transient; its artifact is deleted after EXPORT_RETENTION_HOURS",
    "invoices.InvoiceGenerationRun": "marks a batch running on this instance; its worker does not travel",
    "backups.BackupDestination": "instance-specific destinations, reconfigured after restore",
    "backups.BackupJob": "history of other archives; must never be inside the archive it describes",
    "backups.RestoreJob": "history of restores on this instance; describes archives, is not part of one",
    "django_celery_beat.ClockedSchedule": "scheduler state; see PeriodicTask",
    "django_celery_beat.CrontabSchedule": "scheduler state; see PeriodicTask",
    "django_celery_beat.IntervalSchedule": "scheduler state; see PeriodicTask",
    "django_celery_beat.SolarSchedule": "scheduler state; see PeriodicTask",
    "django_celery_beat.PeriodicTask": "tasks recreated by Beat except for the admin-configured backup schedule",
    "django_celery_beat.PeriodicTasks": "scheduler change marker, not data",
    "metering.ProductionForecastPoint": "derived, refetched within hours",
    "notifications.MeteringAlertState": "transient coverage and email consent must not be replayed on restore",
    "notifications.Notification": "restoring transient notifications would announce old events again",
    # Framework tables.
    "admin.LogEntry": "Django admin history; the audit stream is the record of truth",
    "auth.Permission": "generated by migrations; ids differ per instance",
    "auth.Group": "openZEV uses platform roles and community relationships for access",
    "contenttypes.ContentType": "generated by migrations; ids differ per instance",
    "sessions.Session": "sessions are per-instance and short-lived",
}

# ── helpers ──────────────────────────────────────────────────────────────────


def instance_labels() -> list[str]:
    return [label for _, labels in INSTANCE_SECTIONS for label in labels]


def zev_labels() -> list[str]:
    return [part.label for _, parts in ZEV_SECTIONS for part in parts]


def unscoped_labels() -> list[str]:
    return [label for _, label in UNSCOPED_SECTIONS]


def backed_up_labels() -> set[str]:
    """Every model label some section writes."""
    return {*instance_labels(), *zev_labels(), *unscoped_labels()}
