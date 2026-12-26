"""Notify the account holder of changes to credentials, MFA or sessions.

These notices cannot be disabled or edited by an admin, so the recipient
can identify unexpected changes. Celery handles delivery failures separately
from the account operation. Email address changes have their own confirmation
and notice in ``emails.py``.
"""

import logging
from datetime import datetime, timezone as dt_timezone

from django.conf import settings
from django.core.mail import EmailMessage
from django.db import transaction
from django.utils import timezone

from .emails import request_language

logger = logging.getLogger(__name__)

# The person's own doing, or an administrator's: what to do about it differs.
SELF = "self"
ADMIN = "admin"
RECOVERY = "recovery"
_AUDIENCES_WITH_IP = (SELF, RECOVERY)

# Event → (subject, what happened, who to turn to). ``{detail}`` carries a
# passkey, provider or key name or the remaining recovery code count, never a
# credential.
EVENTS: dict[str, tuple[str, str, str]] = {
    "api_key_created": (
        "An API key was created for your openZEV account",
        "The API key “{detail}” can access your account. Revoke unrecognised keys under Tokens. Changing your password does not revoke them.",
        SELF,
    ),
    "login_linked": (
        "A sign-in method was added to your openZEV account",
        "You can now sign in with “{detail}”. Unlink any provider you do not recognise under Security.",
        SELF,
    ),
    "login_unlinked": (
        "A sign-in method was removed from your openZEV account",
        "The sign-in provider “{detail}” was unlinked from your account.",
        SELF,
    ),
    "passkey_added": (
        "A passkey was added to your openZEV account",
        'A passkey ("{detail}") was added to your account.',
        SELF,
    ),
    "passkey_removed": (
        "A passkey was removed from your openZEV account",
        'The passkey "{detail}" was removed from your account.',
        SELF,
    ),
    "totp_enabled": (
        "An authenticator app was added to your openZEV account",
        "An authenticator app was set up as a second step when you sign in.",
        SELF,
    ),
    "totp_removed": (
        "The authenticator app was removed from your openZEV account",
        "The authenticator app was removed from your account.",
        SELF,
    ),
    "recovery_codes_regenerated": (
        "New recovery codes were generated for your openZEV account",
        "New recovery codes were generated. The previous ones no longer work.",
        SELF,
    ),
    "recovery_code_used": (
        "A recovery code was used to sign in to your openZEV account",
        "Unused codes remaining: {detail}.",
        RECOVERY,
    ),
    "password_changed": (
        "Your openZEV password was changed",
        "The password of your account was changed. Your other devices were signed out.",
        SELF,
    ),
    "password_reset": (
        "Your openZEV password was reset",
        "The password of your account was reset with an emailed link. Every device was signed out. "
        "Two-factor authentication was not changed.",
        SELF,
    ),
    "mfa_reset_by_admin": (
        "Two-factor authentication was reset on your openZEV account",
        "An administrator reset two-factor authentication on your account. Every passkey, "
        "the authenticator app and all recovery codes were removed, and you were signed out "
        "everywhere. You can sign in with your password and set two-factor up again.",
        ADMIN,
    ),
    "sessions_revoked_by_admin": (
        "You were signed out of openZEV everywhere",
        "An administrator signed your account out of every browser and device. "
        "Sign in again to continue.",
        ADMIN,
    ),
}

_EVENTS_IT = {
    "api_key_created": (
        "Creata una chiave API per il suo account openZEV",
        "La chiave API «{detail}» consente di accedere al suo account. Revochi le chiavi che non riconosce "
        "nella scheda Token. Cambiare la password non le revoca.",
    ),
    "login_linked": (
        "Aggiunto un metodo di accesso al suo account openZEV",
        "Ora può accedere con «{detail}». Nella scheda Sicurezza scolleghi i provider che non riconosce.",
    ),
    "login_unlinked": (
        "Rimosso un metodo di accesso dal suo account openZEV",
        "Il provider di accesso «{detail}» è stato scollegato dal suo account.",
    ),
    "recovery_code_used": (
        "Accesso al suo account openZEV con un codice di recupero",
        "Codici di recupero inutilizzati rimasti: {detail}.",
    ),
    "passkey_added": (
        "Aggiunta una passkey al suo account openZEV",
        "Al suo account è stata aggiunta la passkey «{detail}».",
    ),
    "passkey_removed": (
        "Rimossa una passkey dal suo account openZEV",
        "Dal suo account è stata rimossa la passkey «{detail}».",
    ),
    "totp_enabled": (
        "Aggiunta un’app di autenticazione al suo account openZEV",
        "È stata configurata un’app di autenticazione come secondo fattore per l’accesso.",
    ),
    "totp_removed": (
        "Rimossa l’app di autenticazione dal suo account openZEV",
        "L’app di autenticazione è stata rimossa dal suo account.",
    ),
    "recovery_codes_regenerated": (
        "Nuovi codici di recupero per il suo account openZEV",
        "Sono stati generati nuovi codici di recupero. I precedenti non sono più validi.",
    ),
    "password_changed": (
        "Password di openZEV modificata",
        "La password del suo account è stata modificata. Le sessioni sugli altri dispositivi sono state chiuse.",
    ),
    "password_reset": (
        "Password di openZEV reimpostata",
        "La password del suo account è stata reimpostata tramite un link inviato per e-mail. "
        "Le sessioni sono state chiuse su tutti i dispositivi. L’autenticazione a due fattori è rimasta invariata.",
    ),
    "mfa_reset_by_admin": (
        "Autenticazione a due fattori reimpostata per il suo account openZEV",
        "Un amministratore ha reimpostato l’autenticazione a due fattori. Ha rimosso tutte le passkey, "
        "l’app di autenticazione e tutti i codici di recupero. Le sessioni sono state chiuse su tutti i dispositivi. "
        "Acceda di nuovo con la password o con un link di accesso valido e riconfiguri "
        "l’autenticazione a due fattori.",
    ),
    "sessions_revoked_by_admin": (
        "Tutte le sessioni di openZEV sono state chiuse",
        "Un amministratore ha chiuso le sue sessioni in tutti i browser e su tutti i dispositivi. "
        "Per continuare, acceda di nuovo.",
    ),
}

_ADVICE_IT = {
    RECOVERY: (
        "Se non ha effettuato lei l’accesso, disconnetta gli altri dispositivi, cambi la password "
        "se ne ha una e contatti il suo amministratore. In questo caso, o se restano pochi codici, "
        "rigeneri i codici in Account → Sicurezza e conservi il nuovo elenco in un luogo sicuro."
    ),
    SELF: (
        "Se ha effettuato lei la modifica, non deve fare nulla. In caso contrario, acceda a openZEV, "
        "cambi la password, controlli le passkey e l’app di autenticazione in Account → Sicurezza "
        "e contatti il suo amministratore."
    ),
    ADMIN: "Se non si aspettava questa modifica, contatti il suo amministratore.",
}

_EVENTS_FR = {
    "api_key_created": (
        "Création d’une clé API pour votre compte openZEV",
        "La clé API « {detail} » permet d’accéder à votre compte. Sous Compte → Jetons et clés, "
        "révoquez les clés que vous ne reconnaissez pas. Un changement de mot de passe ne les révoque pas.",
    ),
    "login_linked": (
        "Ajout d’un moyen de connexion à votre compte openZEV",
        "Vous pouvez désormais vous connecter avec « {detail} ». Sous Compte → Sécurité, "
        "dissociez les fournisseurs que vous ne reconnaissez pas.",
    ),
    "login_unlinked": (
        "Suppression d’un moyen de connexion à votre compte openZEV",
        "Le fournisseur de connexion « {detail} » a été dissocié de votre compte.",
    ),
    "recovery_code_used": (
        "Connexion à votre compte openZEV avec un code de récupération",
        "Nombre de codes de récupération restants : {detail}.",
    ),
    "passkey_added": (
        "Ajout d’une clé d’accès à votre compte openZEV",
        "La clé d’accès «\u00a0{detail}\u00a0» a été ajoutée à votre compte.",
    ),
    "passkey_removed": (
        "Suppression d’une clé d’accès de votre compte openZEV",
        "La clé d’accès «\u00a0{detail}\u00a0» a été supprimée de votre compte.",
    ),
    "totp_enabled": (
        "Application d’authentification associée à votre compte openZEV",
        "Une application d’authentification a été configurée pour la deuxième étape de la connexion.",
    ),
    "totp_removed": (
        "Application d’authentification dissociée de votre compte openZEV",
        "L’application d’authentification a été dissociée de votre compte.",
    ),
    "recovery_codes_regenerated": (
        "Nouveaux codes de récupération pour votre compte openZEV",
        "De nouveaux codes de récupération ont été générés. Les anciens codes ne sont plus valables.",
    ),
    "password_changed": (
        "Votre mot de passe openZEV a été modifié",
        "Le mot de passe de votre compte a été modifié. Vos sessions ont été fermées sur vos autres appareils.",
    ),
    "password_reset": (
        "Votre mot de passe openZEV a été réinitialisé",
        "Le mot de passe de votre compte a été réinitialisé à l’aide d’un lien envoyé par e-mail. "
        "Vos sessions ont été fermées sur tous vos appareils. L’authentification à deux facteurs reste inchangée.",
    ),
    "mfa_reset_by_admin": (
        "Réinitialisation de l’authentification à deux facteurs de votre compte openZEV",
        "Un administrateur a réinitialisé l’authentification à deux facteurs de votre compte. "
        "Toutes les clés d’accès et tous les codes de récupération ont été supprimés, "
        "l’application d’authentification a été dissociée et toutes vos sessions ont été fermées. "
        "Vous pouvez vous connecter avec votre mot de passe et reconfigurer l’authentification à deux facteurs.",
    ),
    "sessions_revoked_by_admin": (
        "Fermeture de toutes vos sessions openZEV",
        "Un administrateur a fermé toutes vos sessions, quel que soit le navigateur ou l’appareil utilisé. "
        "Reconnectez-vous pour continuer.",
    ),
}

_ADVICE_FR = {
    RECOVERY: (
        "Si vous n’êtes pas à l’origine de cette connexion, déconnectez les autres appareils, "
        "modifiez votre mot de passe si vous en avez un et contactez votre administrateur. "
        "Dans ce cas ou s’il vous reste peu de codes, générez de nouveaux codes sous Compte → Sécurité "
        "et conservez la nouvelle liste en lieu sûr."
    ),
    SELF: (
        "Si vous êtes à l’origine de cette modification, vous n’avez rien à faire. Sinon, connectez-vous, "
        "changez votre mot de passe, vérifiez vos clés d’accès et votre application d’authentification "
        "sous Compte → Sécurité et contactez votre administrateur."
    ),
    ADMIN: "Si vous ne vous attendiez pas à cette intervention, contactez votre administrateur.",
}

_ADVICE = {
    SELF: (
        "If this was you, no action is needed. If it was not, sign in and change your "
        "password, review the passkeys and authenticator app under My Account → Security, "
        "and contact your administrator."
    ),
    ADMIN: "If you did not expect this, contact your administrator.",
    RECOVERY: (
        "If you did not sign in, sign out other devices, change your password if you have one "
        "and contact your administrator. In that case, or when few codes remain, "
        "regenerate your codes under My Account → Security and save the new list somewhere safe."
    ),
}


def compose(user, event: str, *, detail: str = "", when: str | None = None, ip: str | None = None,
            language: str = "en") -> tuple[str, str]:
    """The subject and body for ``event`` — pure, so it is easy to test."""
    subject, what, audience = EVENTS[event]
    if language == "it":
        subject, what = _EVENTS_IT[event]
        greeting, time_label, origin_label = "Buongiorno", "Data e ora", "Indirizzo IP"
        advice = _ADVICE_IT[audience]
        explanation = "Riceve questo avviso per proteggere il suo account. Non può disattivarlo."
        closing = "Cordiali saluti"
    elif language == "fr":
        subject, what = _EVENTS_FR[event]
        greeting, time_label, origin_label = "Bonjour", "Date et heure\u00a0", "Adresse IP\u00a0"
        advice = _ADVICE_FR[audience]
        explanation = (
            "Vous recevez cet avis à chaque modification de la sécurité de votre compte. "
            "Vous ne pouvez pas désactiver ces avis."
        )
        closing = "Cordialement,"
    else:
        greeting, time_label, origin_label = "Hello", "When", "From"
        advice = _ADVICE[audience]
        explanation = "This notice helps protect your account and cannot be turned off."
        closing = "Best regards,"
    moment = _format_when(when)
    lines = [
        f"{greeting} {user.first_name}," if user.first_name else f"{greeting},",
        "",
        what.format(detail=" ".join(detail.split())),
        "",
        f"{time_label}: {moment}",
    ]
    # Older queued notices may still contain an administrator's IP.
    if ip and audience in _AUDIENCES_WITH_IP:
        lines.append(f"{origin_label}: {ip}")
    lines += [
        "",
        advice,
        "",
        explanation,
        "",
        closing,
        "openZEV",
    ]
    return subject, "\n".join(lines)


def _format_when(value: str | None) -> str:
    try:
        moment = datetime.fromisoformat(value) if value else timezone.now()
    except ValueError:
        moment = timezone.now()
    return moment.astimezone(dt_timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def notify(user, event: str, *, request=None, detail: str = "") -> None:
    """Tell ``user`` about a security-relevant change to their account.

    Queue the notice only after commit. A mail or broker problem must not
    turn a successful action into an error response.
    """
    if event not in EVENTS:
        raise ValueError(f"Unknown security event: {event}")
    if not user.email or not user.is_active:
        return

    from .tasks import send_security_notification

    context = {
        "detail": detail,
        "when": timezone.now().isoformat(),
    }
    if EVENTS[event][2] in _AUDIENCES_WITH_IP:
        context["ip"] = getattr(request, "audit_ip_address", None)
    user_id = user.pk

    @transaction.on_commit
    def enqueue():
        try:
            if request is not None:
                context["language"] = request_language(request)
            send_security_notification.delay(user_id, event, context)
        except Exception:
            logger.exception("Could not queue the %s notification for user %s", event, user_id)


def send(user, event: str, *, detail: str = "", when: str | None = None, ip: str | None = None,
         language: str = "en") -> None:
    """Build and send one notification. Raises on a mail failure so the task can retry."""
    subject, body = compose(user, event, detail=detail, when=when, ip=ip, language=language)
    EmailMessage(subject=subject, body=body, from_email=settings.DEFAULT_FROM_EMAIL, to=[user.email]).send(
        fail_silently=False
    )
