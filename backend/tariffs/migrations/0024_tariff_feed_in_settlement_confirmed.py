from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("tariffs", "0023_tariff_feed_in_role"),
    ]

    operations = [
        migrations.AddField(
            model_name="tariff",
            name="feed_in_settlement_confirmed",
            field=models.BooleanField(
                default=False,
                help_text="The grid operator pays the ZEV by agreement, all plants share the premium terms, "
                          "and the agreed allocation pays each producer only once.",
            ),
        ),
    ]
