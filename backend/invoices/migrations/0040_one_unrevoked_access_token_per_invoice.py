"""Retire duplicate printed links without reviving any earlier revocation."""

from itertools import batched, groupby
from operator import itemgetter

from django.db import migrations, models
from django.utils import timezone


def previous_cleanups(events, invoice_ids):
    # Rollback drops only the index. Recognise the exact survivor and
    # timestamp so cleanup cannot be mistaken for a later operator action.
    cleanups = events.filter(
        target_type="invoices.Invoice", target_id__in=[str(pk) for pk in invoice_ids],
        source="system", action_type="invoice_link.legacy_retired", status="success",
    )
    return {
        (zev_id, invoice_id, data.get("retained_id"), data.get("retired_at"))
        for zev_id, invoice_id, data in cleanups.order_by().values_list("zev_id", "target_id", "metadata_json")
    }


def retire_duplicate_links(apps, schema_editor):
    Token = apps.get_model("invoices", "InvoiceAccessToken")
    AuditEvent = apps.get_model("audit", "AuditEvent")
    db = schema_editor.connection
    if db.vendor == "postgresql":
        # Block token writes between cleanup and index creation.
        table = db.ops.quote_name(Token._meta.db_table)
        schema_editor.execute(f"LOCK TABLE {table} IN EXCLUSIVE MODE")

    tokens = Token.objects.using(db.alias)
    live = models.Q(revoked_at__isnull=True)
    # The old action revoked only the newest link. An older duplicate or
    # a link minted during revocation can be the only live one left.
    affected = (
        tokens.order_by().values("invoice_id")
        .annotate(
            active=models.Count("pk", filter=live),
            issued=models.Max("created_at", filter=live),
            cutoff=models.Max("revoked_at"),
        )
        .filter(models.Q(active__gt=1) | models.Q(issued__lte=models.F("cutoff")))
    )
    cutoffs = dict(affected.values_list("invoice_id", "cutoff"))
    events = AuditEvent.objects.using(db.alias)
    now = timezone.now()
    for batch in batched(cutoffs, 500):
        previous = previous_cleanups(events, batch)
        # Match the old reprint and revocation lookup, including timestamp ties.
        rows = (
            tokens.filter(live, invoice_id__in=batch)
            .order_by("invoice_id", "-created_at", "id")
            .values_list("invoice_id", "id", "created_at", "invoice__invoice_number", "invoice__zev_id")
        )
        retired_ids = []
        cleanups = []
        for invoice_id, group in groupby(rows, key=itemgetter(0)):
            links = list(group)
            _, newest, issued, number, zev_id = links[0]
            cutoff = cutoffs[invoice_id]
            retain = cutoff is None or issued > cutoff
            if not retain:
                retain = (zev_id, str(invoice_id), str(newest), cutoff.isoformat()) in previous
            retired = links[1:] if retain else links
            if not retired:
                continue
            retired_ids.extend(row[1] for row in retired)
            cleanups.append(AuditEvent(
                action_category="invoice", action_type="invoice_link.legacy_retired", source="system",
                zev_id=zev_id, target_type="invoices.Invoice", target_id=str(invoice_id), target_display=number,
                summary="Retired legacy invoice links during upgrade.",
                metadata_json={
                    "count": len(retired), "retired_at": now.isoformat(),
                    "retained_id": str(newest) if retain else None,
                },
            ))
        for ids in batched(retired_ids, 500):
            tokens.filter(pk__in=ids).update(revoked_at=now)
        events.bulk_create(cleanups)


class Migration(migrations.Migration):
    dependencies = [
        ("audit", "0006_alter_auditevent_source"),
        ("invoices", "0039_bank_payments"),
    ]

    operations = [
        migrations.RunPython(retire_duplicate_links, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="invoiceaccesstoken",
            constraint=models.UniqueConstraint(
                fields=["invoice"], condition=models.Q(revoked_at__isnull=True),
                name="one_unrevoked_access_token_per_invoice",
            ),
        ),
    ]
