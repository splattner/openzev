"""Fixed system emails about an account's own security.

Deliberately *not* entries in ``EMAIL_TEMPLATE_DEFAULTS``: those are meant to be
customised per installation, and a security notice an admin can reword is one
that can be made to stop saying what happened.
"""

from django.conf import settings
from django.core.mail import EmailMessage
from django.utils import translation


def request_language(request):
    return translation.get_language_from_request(request).split("-")[0]


def setup_code(request, code):
    if request_language(request) == "fr":
        return (
            "Confirmez votre première méthode de connexion locale à openZEV",
            f"Saisissez ce code uniquement dans openZEV pour définir votre premier mot de passe ou votre première clé d’accès\u00a0: {code}\n"
            "Ce code expire cinq minutes après le début de la vérification, même si vous en demandez un nouveau. "
            "Si vous n’êtes pas à l’origine de cette démarche, contactez votre administrateur.",
        )
    if request_language(request) == "it":
        return (
            "Confermi il primo metodo di accesso locale a openZEV",
            f"Per impostare la prima password o passkey, inserisca questo codice solo in openZEV: {code}\n"
            "Il codice scade cinque minuti dopo l’inizio della verifica, anche se ne richiede un altro. "
            "Se non ha avviato la verifica, contatti il suo amministratore.",
        )
    return (
        "Confirm your first local sign-in method for openZEV",
        f"Enter this code only in openZEV to set your first password or passkey: {code}\n"
        "The code expires five minutes after you started verification. A new code does not extend this deadline. "
        "If you did not start setup, contact your administrator.",
    )


_TEAM_NOTICES = {
    "en": (
        "You were added to an openZEV team",
        "An administrator added you to the team “{name}”. You now share its community access.",
        "You were signed out on all devices. Existing API keys, price feed tokens and participant sign-in links "
        "no longer work.",
        "To review or leave the team, open Account → Teams. If you did not expect this, contact your administrator.",
    ),
    "de": (
        "Sie wurden einem openZEV-Team hinzugefügt",
        "Sie wurden dem Team «{name}» hinzugefügt und haben jetzt dessen Zugriffsrechte auf die ZEVs.",
        "Sie wurden auf allen Geräten abgemeldet. Bisherige API-Schlüssel, Preisfeed-Token und Anmeldelinks "
        "für Teilnehmer sind ungültig.",
        "Unter Konto → Teams können Sie das Team prüfen oder verlassen. Falls Sie dies nicht erwartet haben, "
        "wenden Sie sich an die Administration.",
    ),
    "fr": (
        "Ajout à une équipe openZEV",
        "Un administrateur vous a ajouté à l’équipe «\u00a0{name}\u00a0». "
        "Vous bénéficiez des droits d’accès de cette équipe.",
        "Vos sessions ont été fermées sur tous les appareils. Vos clés API, vos jetons de flux de prix et les liens qui "
        "vous permettaient de vous connecter en tant que participant ne sont plus valables.",
        "Pour consulter ou quitter l’équipe, ouvrez Compte → Équipes. Si vous ne vous attendiez pas à cet ajout, "
        "contactez votre administrateur.",
    ),
    "it": (
        "Ora fa parte di un team openZEV",
        "Ora fa parte del team «{name}» e ha gli stessi diritti di accesso del team alle comunità.",
        "Le sessioni sono state chiuse su tutti i dispositivi. Le chiavi API, i token del flusso prezzi e i link "
        "di accesso dei partecipanti non sono più validi.",
        "Per visualizzare o lasciare il team, apra Account → Team. Se non si aspettava questa modifica, "
        "contatti il suo amministratore.",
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


def send_email_change_confirmation(new_email: str, confirm_url: str, *, language="en") -> None:
    if language == "fr":
        subject = "Confirmez votre nouvelle adresse e-mail pour openZEV"
        body = (
            "Bonjour,\n\n"
            "Une demande de changement d’adresse e-mail a été faite pour un compte openZEV. "
            "Pour confirmer le changement, ouvrez le lien suivant dans les 24 heures\u00a0:\n\n"
            f"{confirm_url}\n\n"
            "Après confirmation, vos sessions seront fermées sur tous vos appareils. "
            "Vous pourrez vous reconnecter avec cette adresse.\n\n"
            "Si vous n’avez pas demandé ce changement, ignorez cet e-mail. Votre adresse restera inchangée.\n\n"
            "Cordialement,\nopenZEV"
        )
    elif language == "it":
        subject = "Confermi il nuovo indirizzo e-mail per openZEV"
        body = (
            "Buongiorno,\n\n"
            "È stato richiesto di usare questo indirizzo per un account openZEV.\n"
            "Per confermare la modifica, apra il link seguente.\n\n"
            f"{confirm_url}\n\n"
            "Il link è valido per 24 ore. Dopo la conferma tutte le sue sessioni saranno chiuse "
            "e potrà accedere di nuovo con questo indirizzo.\n\n"
            "Se non ha richiesto la modifica, ignori questa e-mail. Non cambierà nulla.\n\n"
            "Cordiali saluti\nopenZEV"
        )
    else:
        subject = "Confirm your new openZEV email address"
        body = (
            "Hello,\n\n"
            "Someone asked to use this address for an openZEV account.\n"
            "To confirm the change, open the link below:\n\n"
            f"{confirm_url}\n\n"
            "This link is valid for 24 hours. Once you confirm, you will be signed "
            "out everywhere and can sign in again with this address.\n\n"
            "If you did not ask for this, ignore this email — nothing will change.\n\n"
            "Best regards,\nopenZEV"
        )
    EmailMessage(
        subject=subject,
        body=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[new_email],
    ).send(fail_silently=False)


def send_email_change_notice(old_email: str, new_email: str, *, language="en") -> None:
    """Tell the *previous* address, which is what makes a hijack visible."""
    if language == "fr":
        subject = "L’adresse e-mail de votre compte openZEV a changé"
        body = (
            "Bonjour,\n\n"
            f"La nouvelle adresse e-mail de votre compte openZEV est {mask_address(new_email)}. "
            "Vos sessions ont été fermées sur tous vos appareils.\n\n"
            "Si vous avez demandé ce changement, vous n’avez rien à faire. "
            "Dans le cas contraire, contactez immédiatement votre administrateur.\n\n"
            "Cordialement,\nopenZEV"
        )
    elif language == "it":
        subject = "L’indirizzo e-mail del suo account openZEV è cambiato"
        body = (
            "Buongiorno,\n\n"
            f"Il nuovo indirizzo e-mail del suo account openZEV è {mask_address(new_email)}. "
            "Le sue sessioni sono state chiuse su tutti i dispositivi.\n\n"
            "Se ha richiesto la modifica, non deve fare nulla. In caso contrario, "
            "contatti subito il suo amministratore.\n\n"
            "Cordiali saluti\nopenZEV"
        )
    else:
        subject = "Your openZEV email address was changed"
        body = (
            "Hello,\n\n"
            f"The email address of your openZEV account was changed to {mask_address(new_email)}. "
            "You have been signed out everywhere.\n\n"
            "If this was you, no action is needed. If it was not, contact your "
            "administrator right away.\n\n"
            "Best regards,\nopenZEV"
        )
    EmailMessage(
        subject=subject,
        body=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[old_email],
    ).send(fail_silently=True)


def password_reset_message(email: str, reset_url: str, *, language="en") -> EmailMessage:
    from .password_reset import LIFETIME_SECONDS

    if language == "fr":
        subject = "Réinitialisez votre mot de passe openZEV"
        body = (
            "Bonjour,\n\n"
            "Nous avons reçu une demande de réinitialisation du mot de passe du compte openZEV associé "
            "à cette adresse. Pour choisir un nouveau mot de passe, ouvrez le lien suivant :\n\n"
            f"{reset_url}\n\n"
            f"Ce lien à usage unique est valable {LIFETIME_SECONDS // 60} minutes. "
            "Vos sessions seront fermées sur tous vos appareils. Vous pourrez ensuite vous reconnecter "
            "avec votre nouveau mot de passe.\n\n"
            "Si vous n’avez pas fait cette demande, ignorez cet e-mail. Votre mot de passe restera inchangé.\n\n"
            "Cordialement,\nopenZEV"
        )
    elif language == "it":
        subject = "Reimposti la password di openZEV"
        body = (
            "Buongiorno,\n\n"
            "È stata richiesta la reimpostazione della password dell’account openZEV associato "
            "a questo indirizzo. Per scegliere una nuova password, apra il link seguente.\n\n"
            f"{reset_url}\n\n"
            f"Il link è valido per {LIFETIME_SECONDS // 60} minuti e può essere usato una sola volta. "
            "Le sue sessioni saranno chiuse su tutti i dispositivi. Potrà quindi accedere "
            "con la nuova password.\n\n"
            "Se non ha richiesto la reimpostazione, ignori questa e-mail. La password rimarrà invariata.\n\n"
            "Cordiali saluti\nopenZEV"
        )
    else:
        subject = "Reset your openZEV password"
        body = (
            "Hello,\n\n"
            "Someone asked to reset the password of the openZEV account for this address.\n"
            "To choose a new password, open the link below:\n\n"
            f"{reset_url}\n\n"
            f"This link is valid for {LIFETIME_SECONDS // 3600} hour and works once. "
            "You will be signed out everywhere and can then sign in with the new password.\n\n"
            "If you did not ask for this, ignore this email — your password stays as it is.\n\n"
            "Best regards,\nopenZEV"
        )
    return EmailMessage(
        subject=subject,
        body=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[email],
    )
