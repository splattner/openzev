"""Operator password writes revoke sessions and sign-in links."""

from django.contrib.auth.password_validation import validate_password
from django.db import transaction

from zev.onboarding import revoke_active_for_user

from .magic_links import revoke_for_user
from .models import User
from .session_revocation import revoke_sessions


@transaction.atomic
def recover_password(user: User, password: str | None, *, independent: bool = True) -> User:
    user = User.objects.locked().get(pk=user.pk)
    if password is not None:
        validate_password(password, user=user)
    user.set_password(password)
    if independent:
        user.password_from_participant_link = False
        user.must_change_password = False
    user.save(update_fields=["password", "password_from_participant_link", "must_change_password"])
    revoke_sessions(user)
    revoke_active_for_user(user)
    revoke_for_user(user)
    return user
