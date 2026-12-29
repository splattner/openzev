from django.db import migrations, models
from django.db.migrations.exceptions import IrreversibleError


def require_no_demand(apps, schema_editor):
    rows = apps.get_model("tariffs", "Tariff").objects.using(schema_editor.connection.alias)
    if rows.filter(billing_mode="demand").exists():
        raise IrreversibleError("Preserve verified demand records before rolling back.")


class Migration(migrations.Migration):

    dependencies = [
        ('tariffs', '0027_local_price_cap'),
    ]

    operations = [
        migrations.AddField(
            model_name='tariff',
            name='demand_months',
            field=models.JSONField(blank=True, default=dict, editable=False),
        ),
        migrations.AddField(
            model_name='tariff',
            name='price_chf_per_kw',
            field=models.DecimalField(blank=True, decimal_places=5, max_digits=10, null=True),
        ),
        migrations.AddField(
            model_name='tariff',
            name='published_power',
            field=models.JSONField(blank=True, default=list, editable=False),
        ),
        migrations.AlterField(
            model_name='tariff',
            name='billing_mode',
            field=models.CharField(choices=[('energy', 'By energy'), ('percentage_of_energy', 'Percentage of energy tariffs'), ('fixed_share', 'Fixed producer share'), ('demand', 'Monthly connection demand'), ('monthly_fee', 'Monthly fee'), ('yearly_fee', 'Yearly fee'), ('per_metering_point_monthly_fee', 'Per metering point monthly fee'), ('per_metering_point_yearly_fee', 'Per metering point yearly fee'), ('shared_monthly_fee', 'Shared monthly fee (split across participants)'), ('shared_yearly_fee', 'Shared yearly fee (split across participants)')], default='energy', max_length=40),
        ),
        migrations.AlterField(
            model_name='tariff',
            name='source_component',
            field=models.CharField(blank=True, choices=[('power', 'Demand (Leistungspreis)'), ('base', 'Base price (Grundpreis)'), ('energy', 'Energy price (Arbeitspreis)')], default='', help_text='Which price of the published entry this was imported from.', max_length=20),
        ),
        migrations.RunPython(migrations.RunPython.noop, require_no_demand),
    ]
