from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("zev", "0052_access_teams")]

    operations = [
        migrations.AddField(
            model_name="zev",
            name="tariff_overview_note",
            field=models.TextField(
                blank=True,
                help_text=(
                    "Explanation printed on the tariff overview of the valid tariffs, "
                    "for what the prices alone cannot say."
                ),
                max_length=1000,
            ),
        ),
    ]
