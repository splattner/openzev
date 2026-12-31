"""Operator password writes revoke sessions and sign-in links."""

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from zev.onboarding import revoke_active_for_user

from .magic_links import revoke_for_user
from .models import User
from .session_revocation import revoke_sessions


def validate_recovery_target(user: User, *, independent: bool = True) -> None:
    # The signup/invitation records also establish which activation flow can
    # be reissued. Do not delete them or issue credentials ahead of activation.
    if not user.is_active and user.email_verification_tokens.filter(consumed_at__isnull=True).exists():
        raise ValidationError("The account holder must activate the account before you can reset the password.")
    if not independent and user.temporary_password_expired:
        raise ValidationError(
            "The temporary password has expired. Verify the account holder's identity and use recover_password."
        )


@transaction.atomic
def recover_password(user: User, password: str | None, *, independent: bool = True) -> User:
    user = User.objects.locked().get(pk=user.pk)
    validate_recovery_target(user, independent=independent)
    if password is not None:
        validate_password(password, user=user)
    user.set_password(password)
    if independent:
        user.password_from_participant_link = False
        user.must_change_password = False
    user.save(update_fields=["password", "password_from_participant_link", "must_change_password"])
    revoke_sessions(user)
    user.email_verification_tokens.filter(consumed_at__isnull=True).update(consumed_at=timezone.now())
    revoke_active_for_user(user)
    revoke_for_user(user)
    return user
