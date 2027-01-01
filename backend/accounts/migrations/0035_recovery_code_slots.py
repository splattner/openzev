from django.db import migrations, models
from django.db.migrations.exceptions import IrreversibleError


def guard_downgrade(apps, schema_editor):
    codes = apps.get_model("accounts", "MfaRecoveryCode").objects.using(schema_editor.connection.alias)
    if codes.filter(models.Q(slot__gt=0) | models.Q(code_hash__contains="$")).exists():
        raise IrreversibleError(
            "Recovery code password hashes cannot be converted back. Restore the pre-upgrade backup "
            "with the matching openZEV release."
        )


class Migration(migrations.Migration):
    dependencies = [("accounts", "0032_appsettings_map_and_privacy")]

    operations = [
        migrations.AlterField(
            model_name="mfarecoverycode",
            name="code_hash",
            field=models.CharField(editable=False, max_length=128),
        ),
        # Only pre-existing rows get zero. A stale process must not be able
        # to insert another unwrapped digest after the upgrade.
        migrations.AddField(
            model_name="mfarecoverycode",
            name="slot",
            field=models.PositiveSmallIntegerField(default=0, editable=False),
            preserve_default=False,
        ),
        migrations.AddConstraint(
            model_name="mfarecoverycode",
            constraint=models.UniqueConstraint(
                fields=["user", "slot"], condition=models.Q(slot__gt=0), name="unique_user_recovery_slot",
            ),
        ),
        migrations.RunPython(migrations.RunPython.noop, guard_downgrade),
    ]
