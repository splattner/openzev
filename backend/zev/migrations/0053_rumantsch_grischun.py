from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("zev", "0052_access_teams")]

    operations = [
        migrations.AlterField(
            model_name="zev",
            name="invoice_language",
            field=models.CharField(
                choices=[
                    ("de", "Deutsch"), ("fr", "Français"), ("it", "Italiano"),
                    ("rm", "Rumantsch Grischun"), ("en", "English"),
                ],
                default="de",
                help_text="Language used when generating invoice PDFs",
                max_length=2,
            ),
        ),
    ]
