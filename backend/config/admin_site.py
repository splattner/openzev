"""The optional Django admin cannot complete openZEV password setup."""
from django.contrib.admin import AdminSite
from django.contrib.admin.forms import AdminAuthenticationForm


class StaffLoginForm(AdminAuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.must_change_password:
            raise self.get_invalid_login_error()


class StaffSite(AdminSite):
    login_form = StaffLoginForm

    def has_permission(self, request):
        return super().has_permission(request) and not request.user.must_change_password
