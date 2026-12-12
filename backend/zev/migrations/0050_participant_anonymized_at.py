from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("zev", "0049_invoice_rounding"),
    ]

    operations = [
        migrations.AddField(
            model_name="participant",
            name="anonymized_at",
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
        migrations.AddConstraint(
            model_name="participant",
            constraint=models.CheckConstraint(
                condition=models.Q(anonymized_at__isnull=True) | models.Q(user__isnull=True),
                name="anonymized_participant_unlinked",
            ),
        ),
    ]
