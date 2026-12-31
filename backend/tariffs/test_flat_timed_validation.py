from decimal import Decimal

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.urls import path, reverse

from tariffs.admin import TariffAdmin, TariffPeriodAdmin
from tariffs.models import PeriodType, Tariff, TariffPeriod
from tariffs.periods import months_of
from testing.factories import AdminFactory, TariffFactory

pytestmark = pytest.mark.django_db
urlpatterns = [path("admin/", admin.site.urls)]

FLAT = {"period_type": PeriodType.FLAT, "months": "3,1", "price_chf_per_kwh": "0.20"}
HIGH = {
    "period_type": PeriodType.HIGH, "price_chf_per_kwh": "0.30",
    "time_from": "07:00", "time_to": "22:00",
}


@pytest.mark.parametrize(("stored", "submitted"), [(HIGH, FLAT), (FLAT, HIGH)])
def test_full_clean_rejects_flat_and_timed_bands_in_shared_months(stored, submitted):
    tariff = TariffFactory()
    TariffPeriod.objects.create(tariff=tariff, **stored)

    with pytest.raises(ValidationError) as caught:
        TariffPeriod(tariff=tariff, **submitted).full_clean()

    error, = caught.value.error_dict["period_type"]
    assert error.code == "flat_timed_conflict"
    assert error.params["months"] == [1, 3]


def test_full_clean_uses_current_months_and_excludes_the_edited_band():
    tariff = TariffFactory()
    TariffPeriod.objects.create(tariff=tariff, **FLAT)
    high = TariffPeriod.objects.create(tariff=tariff, **HIGH, months="7")
    months_of(high)  # Warm the resolver cache before changing the band.
    high.months = "1"
    with pytest.raises(ValidationError) as caught:
        high.full_clean()
    assert caught.value.error_dict["period_type"][0].params["months"] == [1]

    high.months = "7"
    high.period_type = PeriodType.FLAT
    high.full_clean()


@pytest.mark.parametrize("months", ["x", "²", "7,13"])
def test_full_clean_reports_malformed_masks_on_months(months):
    tariff = TariffFactory()
    TariffPeriod.objects.create(tariff=tariff, **HIGH)

    with pytest.raises(ValidationError) as caught:
        TariffPeriod(tariff=tariff, price_chf_per_kwh="0.20", months=months).full_clean()

    assert list(caught.value.error_dict) == ["months"]
    assert caught.value.error_dict["months"][0].code == "invalid_months"


@pytest.fixture
def admin_request(rf):
    request = rf.post("/")
    request.user = AdminFactory(is_staff=True, is_superuser=True)
    return request


def test_standalone_admin_form_rejects_a_conflicting_band(admin_request):
    tariff = TariffFactory()
    TariffPeriod.objects.create(tariff=tariff, **HIGH)
    form_class = TariffPeriodAdmin(TariffPeriod, admin.site).get_form(admin_request)
    form = form_class(data={**FLAT, "tariff": tariff.pk})

    assert not form.is_valid()
    assert form.errors.as_data()["period_type"][0].code == "flat_timed_conflict"


def inline_formset(request, tariff, rows, *, initial=0):
    tariff_admin = TariffAdmin(Tariff, admin.site)
    obj = None if tariff._state.adding else tariff
    (formset_class, _), = tariff_admin.get_formsets_with_inlines(request, obj)
    prefix = formset_class.get_default_prefix()
    data = {
        f"{prefix}-TOTAL_FORMS": len(rows),
        f"{prefix}-INITIAL_FORMS": initial,
    }
    for index, row in enumerate(rows):
        data.update({f"{prefix}-{index}-{field}": value for field, value in row.items()})
    return formset_class(data=data, instance=tariff, prefix=prefix)


def test_admin_inline_rejects_two_new_conflicting_bands(admin_request):
    tariff = TariffFactory.build()
    formset = inline_formset(admin_request, tariff, [FLAT, HIGH])

    assert not formset.is_valid()
    error, = formset.forms[1].errors.as_data()["period_type"]
    assert error.code == "flat_timed_conflict"
    assert error.params["months"] == [1, 3]


def test_flat_schedule_admin_validation_allows_only_unrestricted_or_unchanged_hours(admin_request):
    tariff = TariffFactory()
    legacy = {**FLAT, "time_from": "07:00", "time_to": "20:00", "weekdays": "0"}
    form_class = TariffPeriodAdmin(TariffPeriod, admin.site).get_form(admin_request)
    form = form_class(data={**legacy, "tariff": tariff.pk})
    assert not form.is_valid()
    assert form.errors.as_data()["period_type"][0].code == "flat_band_schedule"
    formset = inline_formset(admin_request, tariff, [legacy])
    assert not formset.is_valid()
    assert formset.forms[0].errors.as_data()["period_type"][0].code == "flat_band_schedule"

    period = TariffPeriod.objects.create(tariff=tariff, **{**legacy, "weekdays": " 0 "})
    period.refresh_from_db()
    data = {**legacy, "tariff": tariff.pk, "price_chf_per_kwh": "0.24"}
    form = form_class(instance=period, data=data)
    assert form.is_valid(), form.errors
    form = form_class(instance=period, data={**data, "weekdays": "1"})
    assert not form.is_valid()
    assert form.errors.as_data()["period_type"][0].code == "flat_band_schedule"


def test_admin_validates_new_flat_bands_even_when_the_schedule_is_prefilled(admin_request):
    form_class = TariffPeriodAdmin(TariffPeriod, admin.site).get_form(admin_request)
    initial = {**FLAT, "weekdays": "0,1"}
    form = form_class(initial=initial, data={**initial, "tariff": TariffFactory().pk})
    assert "weekdays" not in form.changed_data
    assert not form.is_valid()
    assert form.errors.as_data()["period_type"][0].code == "flat_band_schedule"


def test_admin_inline_checks_stored_bands_omitted_from_the_submission(admin_request):
    tariff = TariffFactory()
    TariffPeriod.objects.create(tariff=tariff, **HIGH)
    formset = inline_formset(admin_request, tariff, [FLAT, HIGH])

    assert not formset.is_valid()
    assert formset.forms[0].errors.as_data()["period_type"][0].code == "flat_timed_conflict"
    assert not formset.forms[1].errors


@pytest.mark.parametrize("delete_high", [False, True])
def test_inline_accepts_resolved_overlap(admin_request, delete_high):
    tariff = TariffFactory()
    high = TariffPeriod.objects.create(tariff=tariff, **HIGH)
    updated_high = {**HIGH, "id": high.pk}
    updated_high.update({"DELETE": "on"} if delete_high else {"months": "7"})
    formset = inline_formset(admin_request, tariff, [updated_high, FLAT], initial=1)

    assert formset.is_valid(), formset.errors
    formset.save()

    expected = {(PeriodType.FLAT, "3,1", Decimal("0.20"))}
    if not delete_high:
        expected.add((PeriodType.HIGH, "7", Decimal("0.30")))
    assert set(tariff.periods.values_list("period_type", "months", "price_chf_per_kwh")) == expected


@pytest.mark.urls(__name__)
def test_admin_change_post_saves_after_deleting_a_conflicting_band(client):
    tariff = TariffFactory()
    flat = TariffPeriod.objects.create(tariff=tariff, **FLAT)
    high = TariffPeriod.objects.create(tariff=tariff, **HIGH)
    client.force_login(get_user_model().objects.create_superuser("tariff-admin", password="flat rate sample phrase"))

    response = client.post(reverse("admin:tariffs_tariff_change", args=[tariff.pk]), {
        "name": "Repaired tariff",
        "zev": tariff.zev_id,
        "category": tariff.category,
        "billing_mode": tariff.billing_mode,
        "energy_type": tariff.energy_type,
        "split_key": tariff.split_key,
        "valid_from": tariff.valid_from.isoformat(),
        "feed_in_pricing_mode": tariff.feed_in_pricing_mode,
        "feed_in_role": tariff.feed_in_role,
        "periods-TOTAL_FORMS": "2",
        "periods-INITIAL_FORMS": "2",
        "periods-0-id": flat.pk,
        "periods-0-tariff": tariff.pk,
        "periods-0-period_type": PeriodType.FLAT,
        "periods-0-months": flat.months,
        "periods-0-price_chf_per_kwh": flat.price_chf_per_kwh,
        "periods-1-id": high.pk,
        "periods-1-tariff": tariff.pk,
        "periods-1-DELETE": "on",
        "_save": "Save",
    })

    assert response.status_code == 302
    assert response.url == reverse("admin:tariffs_tariff_changelist")
    tariff.refresh_from_db()
    assert tariff.name == "Repaired tariff"
    assert list(tariff.periods.values_list("pk", flat=True)) == [flat.pk]
