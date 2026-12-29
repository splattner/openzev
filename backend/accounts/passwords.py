"""Password validation and independent password recovery."""

from django.core.exceptions import ValidationError
from django.db import transaction

from zev.onboarding import revoke_active_for_user

from .initial_password import InitialPasswordValidator
from .magic_links import revoke_for_user
from .models import User
from .session_revocation import revoke_sessions


class AllowedCharactersValidator:
    """Refuse null bytes, which sign-in rejects, and lone surrogates, which cannot be hashed."""

    def validate(self, password, user=None):
        if any(char == "\x00" or "\ud800" <= char <= "\udfff" for char in password):
            raise ValidationError(self.get_help_text(), code="password_invalid_characters")

    def get_help_text(self):
        return "Null and surrogate characters are not allowed."


@transaction.atomic
def recover_password(user: User, password: str | None) -> User:
    """Set an independent password and revoke sessions and sign-in links."""
    user = User.objects.locked().get(pk=user.pk)
    if password is not None:
        InitialPasswordValidator().validate(password, user)
    user.set_password(password)
    user.password_from_participant_link = False
    user.must_change_password = False
    user.save(update_fields=["password", "password_from_participant_link", "must_change_password"])
    revoke_sessions(user)
    revoke_active_for_user(user)
    revoke_for_user(user)
    return user
