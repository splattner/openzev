from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0031_oauthstate_browser_binding"),
    ]

    operations = [
        migrations.AddField(
            model_name="appsettings",
            name="map_tile_url",
            field=models.CharField(blank=True, default="", max_length=2048),
        ),
        migrations.AddField(
            model_name="appsettings",
            name="map_tile_attribution",
            field=models.CharField(blank=True, default="", max_length=250),
        ),
        *[
            migrations.AddField(
                model_name="appsettings",
                name=f"privacy_notice_{language}",
                field=models.TextField(blank=True, default="", max_length=4000),
            )
            for language in ("en", "de", "fr", "it")
        ],
    ]
