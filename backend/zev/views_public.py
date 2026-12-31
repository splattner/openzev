"""Unauthenticated onboarding, reached from the link emailed to a participant.

Companion to ``invoices.views_public``, which serves the equivalent flow for a
participant who already has an invoice. See ``zev.onboarding`` for why this
token is a reusable bearer link rather than a one-shot magic link.
"""
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction

from drf_spectacular.utils import inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    parser_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.parsers import JSONParser
from rest_framework.response import Response

from accounts import public_links
from accounts.permissions import SignInCsrf
from accounts.schema import sign_in_schema
from accounts.sign_in import SignInMethod, complete_sign_in
from accounts.throttling import OnboardingLinkThrottle
from audit.models import AuditActionCategory, AuditEventSource, AuditEventStatus
from audit.services import record_audit_event

from . import onboarding
from .models import Participant, ParticipantOnboardingToken
from .services import LinkRefused, link_account_for, lock_participant_account


@sign_in_schema(request=inline_serializer("OnboardingRequest", fields={
    "prefix": serializers.CharField(), "s": serializers.CharField(),
}))
@api_view(["POST"])
@permission_classes([SignInCsrf])
@parser_classes([JSONParser])
@authentication_classes([])
@throttle_classes([OnboardingLinkThrottle])
@transaction.atomic
def onboarding_consume(request):
    """Sign in as the participant this link was sent to.

    One step rather than invoice access's two: the credential is the token
    itself, emailed to the address already on file, so there is nothing left
    to prove by first asking for a second link the way tier 2 does. Reusable
    and not consumed — see ``ParticipantOnboardingToken`` for why.
    """
    prefix, secret = public_links.credentials_from_body(request.data)
    token = onboarding.resolve(prefix, secret)
    if token is None:
        return Response({"detail": "This link is not valid."}, status=status.HTTP_404_NOT_FOUND)

    participant = token.participant
    try:
        lock_participant_account(participant)
        # Revocation may have committed since resolve(); lock after the participant.
        token.refresh_from_db(from_queryset=ParticipantOnboardingToken.objects.select_for_update())
        if onboarding.resolve(prefix, secret) is None:
            raise LinkRefused(code="token_unavailable")
        user = link_account_for(participant)
    except (LinkRefused, Participant.DoesNotExist, ParticipantOnboardingToken.DoesNotExist, DjangoValidationError) as exc:
        # Do not disclose why the link was rejected.
        record_audit_event(
            action_type="participant_onboarding.consumed",
            action_category=AuditActionCategory.AUTH,
            status=AuditEventStatus.DENIED,
            source=AuditEventSource.ONBOARDING_LINK,
            request=request,
            zev=participant.zev,
            target_type="zev.Participant",
            target=participant,
            target_id=str(participant.pk),
            target_display=participant.full_name,
            summary=f"Refused an onboarding link for participant {participant.full_name}.",
            metadata={"token_prefix": token.prefix, "reason": getattr(exc, "code", None) or "participant_unavailable"},
        )
        return Response({"detail": "This link is not valid."}, status=status.HTTP_404_NOT_FOUND)

    if onboarding.note_use(token):
        record_audit_event(
            action_type="participant_onboarding.consumed",
            action_category=AuditActionCategory.AUTH,
            status=AuditEventStatus.SUCCESS,
            source=AuditEventSource.ONBOARDING_LINK,
            request=request,
            zev=participant.zev,
            user=user,
            target_type="accounts.User",
            target=user,
            target_id=str(user.pk),
            target_display=user.username,
            summary=f"Accepted an onboarding link for {user.username}.",
            metadata={"token_prefix": token.prefix},
        )

    return complete_sign_in(
        request, user, method=SignInMethod.ONBOARDING_LINK, participant_link=True, password_recovery=True,
        success_body={
            "detail": "Signed in.",
            "zev_name": participant.zev.name,
            "participant_name": participant.full_name,
        },
    )
