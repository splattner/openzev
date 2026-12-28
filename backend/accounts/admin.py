from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import AdminPasswordChangeForm, AdminUserCreationForm
from django.db import transaction
from .models import AppSettings, User, VatRate
from .passwords import recover_password


class AccountCreationForm(AdminUserCreationForm):
    def clean(self):
        data = super().clean()
        # Browser setup requires email even when staff normally sign in by username.
        if data.get("set_usable_password") and data.get("email") == "":
            self.add_error("email", self.fields["email"].error_messages["required"])
        return data


class IndependentPasswordChangeForm(AdminPasswordChangeForm):
    """Trusted recovery on save(); commit=False only stages Django's password write."""

    def clean(self):
        # Validate against the same account snapshot recover_password saves.
        self.user = User.objects.locked().get(pk=self.user.pk)
        return super().clean()

    def save(self, commit=True):
        if commit:
            password = (
                self.cleaned_data["password1"] if self.cleaned_data["set_usable_password"] else None
            )
            self.user = recover_password(self.user, password)
            return self.user
        return super().save(commit=False)


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    add_form = AccountCreationForm
    change_password_form = IndependentPasswordChangeForm
    readonly_fields = ("must_change_password",)

    def save_model(self, request, obj, form, change):
        if not change and obj.has_usable_password():
            obj.must_change_password = True
        super().save_model(request, obj, form, change)

    @transaction.atomic
    def user_change_password(self, request, id, form_url=""):
        return super().user_change_password(request, id, form_url)

    list_display = ("username", "email", "first_name", "last_name", "role", "is_active")
    list_filter = ("role", "is_active", "is_staff")
    fieldsets = UserAdmin.fieldsets + (
        ("openZEV", {"fields": ("role", "must_change_password")}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("openZEV", {"fields": ("role", "email", "first_name", "last_name")}),
    )


@admin.register(AppSettings)
class AppSettingsAdmin(admin.ModelAdmin):
    list_display = ("date_format_short", "date_format_long", "date_time_format", "updated_at")


@admin.register(VatRate)
class VatRateAdmin(admin.ModelAdmin):
    list_display = ("rate", "valid_from", "valid_to", "updated_at")
    ordering = ("-valid_from", "-created_at")
