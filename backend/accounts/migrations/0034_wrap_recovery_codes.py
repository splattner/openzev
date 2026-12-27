from django.contrib.auth.hashers import make_password
from django.db import migrations


def wrap_recovery_codes(apps, schema_editor):
    """Upgrade without plaintext. Each completed row survives an interrupted migrate."""
    codes = apps.get_model("accounts", "MfaRecoveryCode").objects.using(schema_editor.connection.alias)
    legacy = codes.filter(slot=0)
    legacy.filter(used_at__isnull=False).exclude(code_hash="").update(code_hash="")
    # Django encodings contain '$', original SHA-256 hex digests never do.
    pending = legacy.filter(used_at__isnull=True).exclude(code_hash__contains="$")
    for pk, digest in pending.order_by("pk").values_list("pk", "code_hash").iterator(chunk_size=100):
        pending.filter(pk=pk).update(code_hash=make_password(digest))


class Migration(migrations.Migration):
    atomic = False
    dependencies = [("accounts", "0033_recovery_code_slots")]

    operations = [
        # 0033 guards against narrowing the column once any codes are wrapped.
        migrations.RunPython(wrap_recovery_codes, migrations.RunPython.noop),
    ]
