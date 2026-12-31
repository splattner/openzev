from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db import transaction
from django.forms import BaseInlineFormSet, ModelForm

from .dynamic.models import DynamicPricePoint, DynamicTariffSource
from .models import PeriodType, Tariff, TariffPeriod


class TariffPeriodForm(ModelForm):
    def _post_clean(self):
        # Compare to the stored schedule before Django applies the form values.
        # Prefilled initial data on an add form is not a stored schedule.
        original = None
        if not self.instance._state.adding and self.instance.period_type == PeriodType.FLAT:
            _, original = self.instance.flat_schedule_key()
        super()._post_clean()
        if self.errors or self.instance.period_type != PeriodType.FLAT:
            return
        _, schedule = self.instance.flat_schedule_key()
        if schedule != original:
            try:
                self.instance.validate_flat_schedule()
            except ValidationError as exc:
                self.add_error(None, exc)


class TariffPeriodInlineForm(TariffPeriodForm):
    def _post_clean(self):
        # Django validates each inline before the full submitted set is available.
        self.instance._defer_flat_timed_validation = True
        try:
            super()._post_clean()
        finally:
            del self.instance._defer_flat_timed_validation


class TariffPeriodInlineFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return

        forms = [form for form in self.forms if form.cleaned_data]
        siblings = []
        if not self.instance._state.adding:
            submitted_ids = [form.instance.pk for form in forms if not form.instance._state.adding]
            # Bands added after the page loaded can be absent from the POST.
            siblings = list(self.instance.periods.exclude(pk__in=submitted_ids))

        for form in forms:
            if self.can_delete and self._should_delete_form(form):
                continue
            try:
                form.instance.validate_flat_timed_conflict(siblings)
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                siblings.append(form.instance)


class TariffPeriodInline(admin.TabularInline):
    model = TariffPeriod
    form = TariffPeriodInlineForm
    formset = TariffPeriodInlineFormSet
    extra = 1


@admin.register(Tariff)
class TariffAdmin(admin.ModelAdmin):
    list_display = ("name", "zev", "category", "billing_mode", "energy_type", "fixed_price_chf", "valid_from", "valid_to")
    list_filter = ("category", "billing_mode", "energy_type", "zev", "split_key")
    inlines = [TariffPeriodInline]

    def get_inlines(self, request, obj=None):
        if obj is not None and obj.dynamic_source_id:
            return []
        return self.inlines


@admin.register(TariffPeriod)
class TariffPeriodAdmin(admin.ModelAdmin):
    form = TariffPeriodForm
    list_display = ("tariff", "period_type", "price_chf_per_kwh", "time_from", "time_to")


@admin.register(DynamicTariffSource)
class DynamicTariffSourceAdmin(admin.ModelAdmin):
    list_display = (
        "label", "tariff_type", "tariff_name", "api_version",
        "last_fetch_status", "last_success_at", "covers_from", "covers_to",
    )
    list_filter = ("api_version", "tariff_type", "last_fetch_status")
    search_fields = ("label", "url", "tariff_name")
    readonly_fields = (
        "last_fetch_status", "last_fetch_at", "last_success_at", "last_fetch_error", "last_fetch_diagnostics",
        "covers_from", "covers_to", "created_at", "updated_at",
        "recovery_from",
    )

    def get_readonly_fields(self, request, obj=None):
        identity = ("url", "api_version", "tariff_type", "tariff_name") if obj else ()
        return self.readonly_fields + identity

    def has_delete_permission(self, request, obj=None):
        # Maintenance goes through the audited API and its source-row lock.
        return False

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if change or not obj.enabled:
            return
        from .tasks import fetch_dynamic_prices

        source_id = str(obj.pk)
        transaction.on_commit(
            lambda: fetch_dynamic_prices.delay(source_id, backfill=True),
            robust=True,
        )


@admin.register(DynamicPricePoint)
class DynamicPricePointAdmin(admin.ModelAdmin):
    list_display = ("source", "valid_from", "valid_to", "price_chf_per_kwh")
    list_filter = ("source",)
    # A year of one series is 35 000 rows, so the default "show me everything"
    # changelist is not a useful entry point — arrive by date.
    date_hierarchy = "valid_from"
    readonly_fields = ("source", "valid_from", "valid_to", "price_chf_per_kwh")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
