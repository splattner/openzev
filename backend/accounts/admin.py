from django.contrib import admin
from django.contrib.admin.forms import AdminPasswordChangeForm as StaffPasswordChangeForm
from django.contrib.admin.utils import unquote
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import AdminPasswordChangeForm, AdminUserCreationForm
from django.contrib.auth.hashers import check_password
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.shortcuts import redirect

from audit.models import AuditActionCategory, AuditEventSource
from audit.services import record_audit_event

from .models import AppSettings, User, VatRate
from .passwords import recover_password, validate_recovery_target


class AccountCreationForm(AdminUserCreationForm):
    def clean(self):
        data = super().clean()
        # Browser setup requires email even when staff normally sign in by username.
        if data.get("set_usable_password") and data.get("email") == "":
            self.add_error("email", self.fields["email"].error_messages["required"])
        return data


class StaffSelfPasswordChangeForm(StaffPasswordChangeForm):
    """Django's own-password view keeps the current Django session only."""

    def clean_old_password(self):
        # Avoid upgrading a hash until the entire form is accepted.
        if not check_password(self.cleaned_data["old_password"], self.user.password):
            raise ValidationError(self.error_messages["password_incorrect"], code="password_incorrect")
        return self.cleaned_data["old_password"]

    @transaction.atomic
    def save(self, commit=True):
        if not commit:
            return super().save(commit=False)
        # The standard form already verified the old password. Refuse to
        # overwrite a concurrent recovery or change by another session.
        locked = User.objects.locked().filter(pk=self.user.pk, is_active=True, is_staff=True).first()
        if locked is None or locked.password != self.user.password:
            raise PermissionDenied
        try:
            self.user = recover_password(locked, self.cleaned_data["new_password1"], independent=False)
        except ValidationError as exc:
            # The account context changed since form validation.
            raise PermissionDenied from exc
        record_audit_event(
            action_category=AuditActionCategory.AUTH, action_type="password.change",
            target_type="accounts.User", target=self.user, target_id=str(self.user.pk), user=self.user,
            source=AuditEventSource.SYSTEM, summary="Changed own password in the Django admin and revoked openZEV sessions.",
        )
        return self.user


admin.site.password_change_form = StaffSelfPasswordChangeForm


class IndependentPasswordChangeForm(AdminPasswordChangeForm):
    """Trusted recovery on save(); commit=False only stages Django's password write."""

    @transaction.atomic
    def clean(self):
        # Validate against the same account snapshot recover_password saves.
        self.user = User.objects.locked().get(pk=self.user.pk)
        try:
            validate_recovery_target(self.user)
        except ValidationError as exc:
            # Django's change-password template only renders individual field errors.
            self.add_error("usable_password" if "usable_password" in self.fields else "password1", exc)
            return self.cleaned_data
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
        if self.get_object(request, unquote(id)) == request.user:
            # Self-service always requires the current password. Django would
            # otherwise refresh this admin session after a privileged reset.
            return redirect("admin:password_change")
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
