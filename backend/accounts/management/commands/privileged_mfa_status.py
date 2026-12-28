"""Read-only, aggregate rollout inventory. Never print identities or credentials."""

from django.conf import settings
from django.core.management.base import BaseCommand

from accounts import mfa_crypto, privileged_mfa
from accounts.models import User
from analytics.models import AnalyticsToken
from analytics.scope import needs_privileged_access


class Command(BaseCommand):
    help = "Count current privileged accounts, configured factors and API keys requiring rotation."

    def handle(self, *args, **options):
        total = missing = admins = ready_admins = unreadable = rotate = 0
        for user in User.objects.filter(is_active=True).iterator():
            if not privileged_mfa.privileged(user):
                continue
            total += 1
            admins += user.is_admin
            device = getattr(user, "totp_device", None)
            ready = user.webauthn_credentials.exists()
            if device and device.is_active:
                try:
                    mfa_crypto.decrypt_secret(bytes(device.secret_encrypted))
                    ready = True
                except mfa_crypto.MfaCryptoError:
                    unreadable += 1
            missing += not ready
            ready_admins += user.is_admin and ready
            rotate += sum(key.is_active for key in user.api_keys.filter(issued_with_mfa=False))
        at = settings.PRIVILEGED_MFA_ENFORCE_AT
        self.stdout.write("Privileged MFA enforced" if privileged_mfa.enforcing() else f"Deferred until {at.isoformat()}")
        self.stdout.write(f"Privileged accounts: {total}. Without passkey or readable TOTP: {missing}.")
        self.stdout.write(f"Administrators with a passkey or readable TOTP: {ready_admins}/{admins}.")
        self.stdout.write(f"Unreadable TOTP devices: {unreadable}. Active API keys requiring rotation: {rotate}.")
        tokens = AnalyticsToken.objects.filter(
            created_by__is_active=True, issued_with_mfa=False, revoked_at=None,
        ).select_related("participant", "created_by", "zev")
        rotate_analytics = sum(token.is_active and needs_privileged_access(token) for token in tokens.iterator())
        self.stdout.write(f"Privileged analytics tokens requiring rotation: {rotate_analytics}.")
        self.stdout.write("Verify real sign-in and recovery before cutover. Counts cannot verify devices or origin.")
