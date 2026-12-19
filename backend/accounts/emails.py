"""Fixed system emails about an account's own security.

Deliberately *not* entries in ``EMAIL_TEMPLATE_DEFAULTS``: those are meant to be
customised per installation, and a security notice an admin can reword is one
that can be made to stop saying what happened.
"""

from django.conf import settings
from django.core.mail import EmailMessage


_TEAM_NOTICES = {
    "en": (
        "You were added to an OpenZEV team",
        "An administrator added you to the team “{name}”. You now share its community access.",
        "You were signed out on all devices. Existing API keys, price feed tokens and participant sign-in links "
        "no longer work.",
        "To review or leave the team, open Account → Teams. If you did not expect this, contact your administrator.",
    ),
    "de": (
        "Sie wurden einem OpenZEV-Team hinzugefügt",
        "Sie wurden dem Team «{name}» hinzugefügt und haben jetzt dessen Zugriffsrechte auf die ZEVs.",
        "Sie wurden auf allen Geräten abgemeldet. Bisherige API-Schlüssel, Preisfeed-Token und Anmeldelinks "
        "für Teilnehmende sind ungültig.",
        "Unter Konto → Teams können Sie das Team prüfen oder verlassen. Falls Sie dies nicht erwartet haben, "
        "wenden Sie sich an die Administration.",
    ),
    "fr": (
        "Vous avez rejoint une équipe OpenZEV",
        "Un administrateur vous a ajouté à l’équipe « {name} ». Vous bénéficiez désormais de ses accès aux communautés.",
        "Vos sessions ont été fermées sur tous les appareils. Les clés API, les jetons de flux de prix et les liens "
        "de connexion des participants ne fonctionnent plus.",
        "Pour consulter ou quitter l’équipe, ouvrez Compte → Équipes. Si cet ajout est inattendu, "
        "contactez votre administrateur.",
    ),
    "it": (
        "Fai parte di un nuovo team OpenZEV",
        "Un amministratore ti ha aggiunto al team «{name}». Ora hai i suoi diritti di accesso alle comunità.",
        "Le sessioni sono state chiuse su tutti i dispositivi. Le chiavi API, i token del flusso prezzi e i link "
        "di accesso dei partecipanti non sono più validi.",
        "Per vedere o lasciare il team, apri Account → Team. Se non ti aspettavi questa modifica, "
        "contatta il tuo amministratore.",
    ),
}


def team_membership_notice(email, team_name, language, *, first_access):
    """A membership can retire credentials. Keep this separate from editable invitations."""
    subject, added, retired, action = _TEAM_NOTICES.get(language, _TEAM_NOTICES["en"])
    lines = [added.format(name=" ".join(team_name.split()))]
    if first_access:
        lines.append(retired)
    lines.extend([action, f"{settings.FRONTEND_URL.rstrip('/')}/account?tab=teams"])
    return EmailMessage(subject=subject, body="\n\n".join(lines), from_email=settings.DEFAULT_FROM_EMAIL, to=[email])


def mask_address(email: str) -> str:
    """``jane@example.com`` → ``j***@example.com``: enough to recognise, not
    enough to hand the new address to whoever reads the old mailbox."""
    local, _, domain = email.partition("@")
    return f"{local[:1]}***@{domain}" if domain else "***"


def send_email_change_confirmation(new_email: str, confirm_url: str) -> None:
    EmailMessage(
        subject="Confirm your new OpenZEV email address",
        body=(
            "Hello,\n\n"
            "Someone asked to use this address for an OpenZEV account.\n"
            "To confirm the change, open the link below:\n\n"
            f"{confirm_url}\n\n"
            "This link is valid for 24 hours. Once you confirm, you will be signed "
            "out everywhere and can sign in again with this address.\n\n"
            "If you did not ask for this, ignore this email — nothing will change.\n\n"
            "Best regards,\nOpenZEV"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[new_email],
    ).send(fail_silently=False)


def send_email_change_notice(old_email: str, new_email: str) -> None:
    """Tell the *previous* address, which is what makes a hijack visible."""
    EmailMessage(
        subject="Your OpenZEV email address was changed",
        body=(
            "Hello,\n\n"
            f"The email address of your OpenZEV account was changed to {mask_address(new_email)}. "
            "You have been signed out everywhere.\n\n"
            "If this was you, no action is needed. If it was not, contact your "
            "administrator right away.\n\n"
            "Best regards,\nOpenZEV"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[old_email],
    ).send(fail_silently=True)


def send_password_reset_link(email: str, reset_url: str) -> None:
    from .password_reset import LIFETIME_SECONDS

    EmailMessage(
        subject="Reset your OpenZEV password",
        body=(
            "Hello,\n\n"
            "Someone asked to reset the password of the OpenZEV account for this address.\n"
            "To choose a new password, open the link below:\n\n"
            f"{reset_url}\n\n"
            f"This link is valid for {LIFETIME_SECONDS // 3600} hour and works once. "
            "You will be signed out everywhere and can then sign in with the new password.\n\n"
            "If you did not ask for this, ignore this email — your password stays as it is.\n\n"
            "Best regards,\nOpenZEV"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[email],
    ).send(fail_silently=False)
