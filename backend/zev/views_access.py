"""Manage per-ZEV access grants (access grants spec §§7.1, 8).

Admins and managers can grant access by email or party. An account with
independent credentials receives a notice. A new account or one needing
independent sign-in receives an invitation if the caller may invite it.
A team offer grants access only after a team admin accepts it.
Managers cannot remove the last manager.

The list includes read-only management entries derived from issuer and
representative roles. Change those through the party role (ADR 0028).
"""

from __future__ import annotations

import logging

from django.conf import settings
from django.core.mail import EmailMessage
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import F, Prefetch, Q, prefetch_related_objects
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import EmailVerificationToken, User, UserRole
from audit.models import AuditActionCategory, AuditEventStatus
from audit.services import record_audit_event
from config.logging import Event
from config.safe_format import render_with_fallback

from . import access
from .team_access import account_summary, available_organisation, cancel_replacement, offer_access, roster_rows, team_summary
from .models import Party, Team, Zev, ZevAccessGrant, ZevAccessRole
from .services import (
    build_unique_username, requires_independent_login, has_independent_login_credentials,
    is_pending_invitation, issue_invitation,
)

logger = logging.getLogger(__name__)

LAST_MANAGER_MESSAGE = "A ZEV needs at least one manager."
DISABLED_MESSAGE = "This ZEV is disabled. Ask an admin to re-enable it first."


# ── serializers ──────────────────────────────────────────────────────────────


class ZevAccessGrantSerializer(serializers.ModelSerializer):
    user = serializers.SerializerMethodField()
    team = serializers.SerializerMethodField()
    granted_by = serializers.SerializerMethodField()
    is_active = serializers.SerializerMethodField()
    source = serializers.SerializerMethodField()

    class Meta:
        model = ZevAccessGrant
        fields = ["id", "zev", "role", "valid_from", "valid_to", "is_active", "granted_by", "created_at", "user", "team", "source"]
        read_only_fields = fields

    def get_source(self, grant):
        return "grant"

    def get_user(self, grant):
        return account_summary(grant.user) if grant.user_id else None

    def get_team(self, grant):
        if grant.team_id:
            return team_summary(grant.team, roster=self.context.get("roster") and self.get_is_active(grant))
        return None

    def get_granted_by(self, grant):
        by = grant.granted_by
        return None if by is None else {"id": by.pk, "full_name": by.get_full_name() or by.email or by.username}

    def get_is_active(self, grant):
        today = timezone.localdate()
        return grant.valid_from <= today and (grant.valid_to is None or grant.valid_to >= today)


def role_access_entry(account, row, *, roster=False) -> dict:
    """Return read-only management access derived from a party role."""
    today = timezone.localdate()
    return {
        "id": f"role-{row.pk}-{account.pk if account else row.party.team_id}",
        "zev": str(row.zev_id),
        "role": ZevAccessRole.MANAGER,
        "valid_from": row.valid_from.isoformat(),
        "valid_to": row.valid_to.isoformat() if row.valid_to else None,
        "is_active": row.valid_from <= today and (row.valid_to is None or row.valid_to >= today),
        "granted_by": None,
        "created_at": row.created_at.isoformat(),
        "user": account_summary(account) if account else None,
        "team": None if account else team_summary(row.party.team, roster=roster),
        "source": "role",
        "party_role": {"role": row.role, "party": str(row.party_id), "party_display_name": row.party.display_name},
    }


class ZevAccessCreateSerializer(serializers.Serializer):
    """Give access to one email address, party or team."""

    email = serializers.EmailField(required=False)
    party = serializers.PrimaryKeyRelatedField(queryset=Party.available(), required=False)
    team = serializers.UUIDField(required=False)
    organisation = serializers.UUIDField(required=False)
    role = serializers.ChoiceField(choices=ZevAccessRole.choices)
    valid_to = serializers.DateField(required=False, allow_null=True)

    def validate(self, attrs):
        if len({"email", "party", "team"}.intersection(attrs)) != 1:
            raise serializers.ValidationError({"email": ["Give one email address, party or team."]})
        if "organisation" in attrs and (
            "team" not in attrs or attrs["role"] != ZevAccessRole.MANAGER or attrs.get("valid_to")
        ):
            raise serializers.ValidationError({"organisation": "Only team management can follow an organisation."})
        return attrs

    def validate_valid_to(self, value):
        if value is not None and value < timezone.localdate():
            raise serializers.ValidationError("The end date cannot be in the past.")
        return value


class ZevAccessUpdateSerializer(serializers.Serializer):
    start_today = serializers.BooleanField(required=False)
    role = serializers.ChoiceField(choices=ZevAccessRole.choices, required=False)
    valid_to = serializers.DateField(required=False, allow_null=True)

    def validate_valid_to(self, value):
        if value is not None and value < timezone.localdate():
            raise serializers.ValidationError("The end date cannot be in the past.")
        return value


# ── emails ───────────────────────────────────────────────────────────────────


def _send_access_email(
    *, template_key: str, defaults_by_language: dict, zev, grant, to: str, link_url: str, valid_days=None
) -> None:
    """Render and send one of the two access emails; raises on a send failure.

    Shipped defaults follow the ZEV's invoice language. A global override
    replaces them; invalid overrides fall back to that language's default.
    """
    from invoices.email_context import build_zev_access_email_context
    from invoices.models import ZEV_ACCESS_ROLE_NAMES_BY_LANGUAGE, EmailTemplate

    language = zev.invoice_language if zev.invoice_language in defaults_by_language else "en"
    defaults = defaults_by_language[language]
    override = EmailTemplate.objects.filter(template_key=template_key).first()
    inviter = grant.granted_by
    context = build_zev_access_email_context(
        zev_name=zev.name,
        role_name=ZEV_ACCESS_ROLE_NAMES_BY_LANGUAGE[language][grant.role],
        inviter_name=(inviter.get_full_name() or inviter.email) if inviter else "openZEV",
        link_url=link_url,
        valid_days=valid_days,
    )

    def render(template: str, fallback: str) -> str:
        return render_with_fallback(
            template,
            fallback,
            context,
            on_error=lambda _exc: logger.warning(
                "Invalid %s template; using default.", template_key
            ),
        )

    EmailMessage(
        subject=render(override.subject if override else defaults["subject"], defaults["subject"]),
        body=render(override.body if override else defaults["body"], defaults["body"]),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[to],
    ).send(fail_silently=False)


def send_invitation(zev, grant, token) -> None:
    from invoices.models import ZEV_ACCESS_INVITATION_EMAIL_DEFAULTS_BY_LANGUAGE

    _send_access_email(
        template_key="zev_access_invitation",
        defaults_by_language=ZEV_ACCESS_INVITATION_EMAIL_DEFAULTS_BY_LANGUAGE,
        zev=zev,
        grant=grant,
        to=grant.user.email,
        link_url=f"{settings.FRONTEND_URL.rstrip('/')}/verify-email#token={token.token}",
        valid_days=EmailVerificationToken.LIFETIMES[EmailVerificationToken.Purpose.INVITATION].days,
    )


def send_granted_notice(zev, grant) -> None:
    from invoices.models import ZEV_ACCESS_GRANTED_EMAIL_DEFAULTS_BY_LANGUAGE

    _send_access_email(
        template_key="zev_access_granted",
        defaults_by_language=ZEV_ACCESS_GRANTED_EMAIL_DEFAULTS_BY_LANGUAGE,
        zev=zev,
        grant=grant,
        to=grant.user.email,
        link_url=f"{settings.FRONTEND_URL.rstrip('/')}/login",
    )


# ── views ────────────────────────────────────────────────────────────────────


def _audit(request, zev, *, action_type, summary, grant=None, user=None, event_status=AuditEventStatus.SUCCESS,
           metadata=None, changes=None):
    target_user = user or (grant.user if grant else None)
    team = grant.team if grant else None
    if team:
        metadata = {"team": team_summary(team), **(metadata or {})}
    record_audit_event(
        request=request,
        action_category=AuditActionCategory.GOVERNANCE,
        action_type=action_type,
        target_type="zev.ZevAccessGrant",
        target=grant,
        target_id=str(grant.pk) if grant else "",
        target_display=(target_user.email or target_user.username) if target_user else (team.name if team else ""),
        summary=summary,
        status=event_status,
        zev=zev,
        metadata={"user_id": target_user.pk if target_user else None, **(metadata or {})},
        changes=changes,
    )


def audit_team_revocation(request, grant):
    cancel_replacement(request, grant)
    _audit(
        request, grant.zev, action_type="zev_access.revoke", grant=grant,
        summary=f"Revoked team {grant.team.name}’s access to {grant.zev.name}.",
        metadata={"grant": str(grant.pk), "role": grant.role},
    )


def cancel_unused_invitation(user):
    """Release a pending login only after its last source of access goes."""
    if not is_pending_invitation(user) or (
        user.is_admin or user.may_create_zev or user.team_memberships.exists()
        or user.zev_grants.filter(Q(valid_to__isnull=True) | Q(valid_to__gte=timezone.localdate())).exists()
        or access.role_holdings(user).exists()
    ):
        return False
    if not user.participations.exists() and not user.independent_login_required:
        user.delete()
        return True
    user.is_active = True
    user.save(update_fields=["is_active"])
    user.email_verification_tokens.filter(
        purpose=EmailVerificationToken.Purpose.INVITATION, consumed_at__isnull=True,
    ).update(consumed_at=timezone.now())
    return False


class _ZevAccessBase(APIView):
    permission_classes = [IsAuthenticated]

    def visible_zev(self, request, zev_id) -> Zev:
        """The ZEV, or 404 for anyone who cannot see it (never confirm it exists)."""
        zev = get_object_or_404(Zev, pk=zev_id)
        if not access.can_view(request.user, zev):
            raise Http404
        return zev

    def refuse_write(self, request, zev, *, action_type):
        """A response refusing a write, or ``None`` when the caller may write."""
        if not access.can_manage(request.user, zev):
            _audit(request, zev, action_type=action_type, summary=f"Denied access change on {zev.name}: not a manager.",
                   event_status=AuditEventStatus.DENIED)
            return Response({"detail": "Only a manager of this ZEV can change who has access."},
                            status=status.HTTP_403_FORBIDDEN)
        if zev.disabled_at is not None and not request.user.is_admin:
            return Response({"detail": DISABLED_MESSAGE}, status=status.HTTP_400_BAD_REQUEST)
        return None

    def lock_recipient(self, grant):
        if grant.team_id:
            grant.team = get_object_or_404(Team.objects.select_for_update(), pk=grant.team_id)
        else:
            grant.user = get_object_or_404(User.objects.locked(), pk=grant.user_id)

    def grant_in(self, zev, pk) -> ZevAccessGrant:
        """A grant of this ZEV that is in effect or yet to start (ended ones are history)."""
        today = timezone.localdate()
        grants = ZevAccessGrant.objects.select_related("user", "team", "granted_by").filter(zev=zev)
        grants = grants.exclude(valid_to__lt=today)
        return get_object_or_404(grants, pk=pk)


class ZevAccessListView(_ZevAccessBase):
    """List grants and role-based access, grant personal access or offer team access.

    POST requires ``role`` and one of ``email``, ``party`` or ``team``. A team offer
    may follow an organisation's managing roles instead of a dated grant.
    """

    def get(self, request, zev_id):
        zev = self.visible_zev(request, zev_id)
        grants = ZevAccessGrant.objects.filter(zev=zev).select_related("user", "team", "granted_by")
        if request.query_params.get("include_ended") not in ("true", "1"):
            grants = grants.exclude(valid_to__lt=timezone.localdate())
        grants = list(grants.order_by("role", F("user__email").asc(nulls_last=True), "valid_from", "id"))
        roster = access.can_manage(request.user, zev)
        roles = []
        managing = list(access.managing_roles(zev))
        if roster:
            today = timezone.localdate()
            teams = [g.team for g in grants if g.team_id and g.valid_from <= today
                     and (not g.valid_to or today <= g.valid_to)]
            teams.extend(row.party.team for row in managing if row.party.team_id)
            prefetch_related_objects(teams, Prefetch("memberships", queryset=roster_rows(), to_attr="roster"))
        for row in managing:
            roles.extend(role_access_entry(account, row) for account in access.party_accounts(row.party))
            if row.party.team_id:
                roles.append(role_access_entry(None, row, roster=roster))
        return Response(ZevAccessGrantSerializer(grants, many=True, context={"roster": roster}).data + roles)

    @transaction.atomic
    def offer_team(self, request, zev, team, role, valid_to=None, organisation=None):
        access.lock_zevs(zev)
        team = Team.objects.select_for_update().filter(pk=team, retired_at=None).first()
        party = available_organisation(zev, organisation) if organisation else None
        access.refresh_write_access(request.user, zev)
        refusal = self.refuse_write(request, zev, action_type="team.offer")
        if refusal is not None:
            return refusal
        if not team:
            raise serializers.ValidationError({"team": "Unknown team."})
        if organisation:
            if not party or zev.team_offers.filter(
                organisation_id=organisation, expires_on__gte=timezone.localdate(),
            ).exists():
                raise serializers.ValidationError({"organisation": "Choose an available organisation of this ZEV."})
        elif team.zev_grants.filter(zev=zev).exclude(valid_to__lt=timezone.localdate()).exists():
            raise serializers.ValidationError({"team": "This team already has a grant. Change its role instead."})
        return Response(offer_access(request, zev, team, role, valid_to, organisation=party), status=202)

    def post(self, request, zev_id):
        zev = self.visible_zev(request, zev_id)
        refusal = self.refuse_write(request, zev, action_type="zev_access.grant")
        if refusal is not None:
            return refusal
        payload = ZevAccessCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        role = payload.validated_data["role"]
        valid_to = payload.validated_data.get("valid_to")
        if "team" in payload.validated_data:
            return self.offer_team(request, zev, **payload.validated_data)
        party = payload.validated_data.get("party")
        field = "party" if party is not None else "email"
        with transaction.atomic():
            if party is not None:
                party = get_object_or_404(Party.objects.select_for_update(), pk=party.pk)
                if party.zev_id != zev.pk:
                    return Response({"party": ["The party belongs to another ZEV."]}, status=status.HTTP_400_BAD_REQUEST)
                accounts = access.party_accounts(party)
                if accounts:
                    account, email = accounts[0], accounts[0].email
                elif party.email.strip():
                    email = party.email.strip()
                    account = User.objects.filter(email__iexact=email).order_by("pk").first()
                else:
                    return Response(
                        {"party": ["This party has no email address to send an invitation to. Add one first."]},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
            else:
                email = payload.validated_data["email"].strip()
                account = User.objects.filter(email__iexact=email).order_by("pk").first()
            if account is not None:
                # Concurrent grants for this account wait here, then see each other's grant.
                account = get_object_or_404(User.objects.locked(), pk=account.pk)
            access.refresh_write_access(request.user, zev)
            refusal = self.refuse_write(request, zev, action_type="zev_access.grant")
            if refusal is not None:
                return refusal
            if account is not None and account.is_admin:
                return Response({field: ["Admins already have access to every ZEV."]}, status=status.HTTP_400_BAD_REQUEST)
            if account is not None and ZevAccessGrant.objects.filter(
                zev=zev, user=account, valid_to__isnull=True
            ).exists():
                return Response(
                    {field: ["This account already has access to this ZEV. Change its role instead."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            needs_invitation = account is None
            if needs_invitation:
                account = User.objects.create_user(
                    username=build_unique_username(first_name="", last_name="", email=email, fallback="user"),
                    email=email,
                    role=UserRole.USER,
                    is_active=False,
                )
                account.set_unusable_password()
                account.save(update_fields=["password"])
            else:
                needs_invitation = not has_independent_login_credentials(account)
                if needs_invitation and not request.user.is_admin:
                    if (
                        requires_independent_login(account)
                        or not account.participations.filter(zev=zev).exists()
                        or account.participations.exclude(zev=zev).exists()
                    ):
                        _audit(
                            request, zev, action_type="zev_access.invite", user=account,
                            summary=f"Denied invitation on {zev.name}: account outside participant scope.",
                            event_status=AuditEventStatus.DENIED,
                        )
                        return Response(
                            {field: ["Only an admin can invite this account."]},
                            status=status.HTTP_403_FORBIDDEN,
                        )
                if needs_invitation:
                    account.is_active = False
                    account.save(update_fields=["is_active"])
            token = issue_invitation(account) if needs_invitation else None
            try:
                grant = ZevAccessGrant.objects.create(
                    zev=zev, user=account, role=role, valid_from=timezone.localdate(), valid_to=valid_to,
                    granted_by=request.user,
                )
            except DjangoValidationError as exc:
                raise serializers.ValidationError({field: exc.messages}) from exc
            if party is not None and not access.party_accounts(party):
                party.user = account
                party.save(update_fields=["user", "updated_at"])
        access.invalidate(account)

        email_sent = True
        try:
            if needs_invitation:
                send_invitation(zev, grant, token)
            else:
                send_granted_notice(zev, grant)
        except Exception as exc:  # noqa: BLE001 - the grant stands; the response and the trail say the mail did not go
            logger.error(Event.ACCESS_EMAIL_FAILED, extra={"exception_class": type(exc)})
            email_sent = False

        action_type = "zev_access.invite" if needs_invitation else "zev_access.grant"
        verb = "Invited" if needs_invitation else "Gave"
        _audit(
            request, zev, action_type=action_type, grant=grant,
            summary=f"{verb} {email} {role} access to {zev.name}.",
            event_status=AuditEventStatus.SUCCESS if email_sent else AuditEventStatus.FAILED,
            metadata={
                "role": role, "email_sent": email_sent, "valid_to": valid_to.isoformat() if valid_to else None,
                "party": str(party.pk) if party is not None else None,
            },
        )
        data = ZevAccessGrantSerializer(grant).data
        data["email_sent"] = email_sent
        return Response(data, status=status.HTTP_201_CREATED)


class ZevAccessDetailView(_ZevAccessBase):
    """Change the role or end date, explicitly start today, or revoke a grant."""

    def patch(self, request, zev_id, pk):
        zev = self.visible_zev(request, zev_id)
        refusal = self.refuse_write(request, zev, action_type="zev_access.change")
        if refusal is not None:
            return refusal
        self.grant_in(zev, pk)  # Preserve 404 before payload validation for an unknown grant.
        payload = ZevAccessUpdateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data

        try:
            with transaction.atomic():
                access.lock_zevs(zev)
                grant = self.grant_in(zev, pk)
                self.lock_recipient(grant)
                access.refresh_write_access(request.user, zev)
                refusal = self.refuse_write(request, zev, action_type="zev_access.change")
                if refusal is not None:
                    return refusal
                role = data.get("role", grant.role)
                losing_manager = grant.role == ZevAccessRole.MANAGER and (
                    role != ZevAccessRole.MANAGER or data.get("valid_to") is not None
                )
                if losing_manager and access.is_last_manager(grant):
                    return Response({"detail": LAST_MANAGER_MESSAGE}, status=status.HTTP_400_BAD_REQUEST)

                today = timezone.localdate()
                start_now = data.get("start_today", False)
                if start_now and (grant.valid_from <= today or role != grant.role):
                    raise serializers.ValidationError({"start_today": "Start a scheduled grant separately."})
                starts = today if start_now else max(today, grant.valid_from)
                if data.get("valid_to") is not None and data["valid_to"] < starts:
                    return Response({"valid_to": ["The end date cannot be before the start."]},
                                    status=status.HTTP_400_BAD_REQUEST)

                if grant.team_id:
                    end = data.get("valid_to", grant.valid_to)
                    extends = grant.valid_to and (not end or end > grant.valid_to)
                    if start_now or extends or (role != grant.role and role == ZevAccessRole.MANAGER):
                        if grant.role == ZevAccessRole.MANAGER and role != grant.role:
                            raise serializers.ValidationError({"role": "Reduce the role separately."})
                        offer = offer_access(request, zev, grant.team, role, end, grant=grant, start_now=start_now)
                        return Response(offer, status=202)
                    if role != grant.role or end != grant.valid_to:
                        cancel_replacement(request, grant)

                before = {"role": grant.role, "valid_from": grant.valid_from, "valid_to": grant.valid_to}
                if start_now:
                    grant.valid_from = today
                    grant.save(update_fields=["valid_from", "updated_at"])
                if role != grant.role:
                    grant = access.change_role(grant, role, by=request.user)
                    grant = ZevAccessGrant.objects.select_related("user", "team", "granted_by").get(pk=grant.pk)
                if "valid_to" in data:
                    grant.valid_to = data["valid_to"]
                    grant.save(update_fields=["valid_to", "updated_at"])
                after = {"role": grant.role, "valid_from": grant.valid_from, "valid_to": grant.valid_to}
                _audit(
                    request, zev, action_type="zev_access.change", grant=grant,
                    summary=f"Changed {grant.team.name if grant.team_id else grant.user.email or grant.user.username}'s access to {zev.name}.",
                    changes={key: {"before": before[key], "after": after[key]} for key in before if before[key] != after[key]},
                )
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"detail": exc.messages}) from exc
        access.invalidate(grant.user)
        return Response(ZevAccessGrantSerializer(grant).data)

    def delete(self, request, zev_id, pk):
        zev = self.visible_zev(request, zev_id)
        refusal = self.refuse_write(request, zev, action_type="zev_access.revoke")
        if refusal is not None:
            return refusal
        with transaction.atomic():
            access.lock_zevs(zev)
            grant = self.grant_in(zev, pk)
            self.lock_recipient(grant)
            user = grant.user
            access.refresh_write_access(request.user, zev)
            refusal = self.refuse_write(request, zev, action_type="zev_access.revoke")
            if refusal is not None:
                return refusal
            display = grant.team.name if grant.team_id else user.email or user.username
            if grant.role == ZevAccessRole.MANAGER and access.is_last_manager(grant):
                return Response({"detail": LAST_MANAGER_MESSAGE}, status=status.HTTP_400_BAD_REQUEST)
            if grant.team_id:
                # Same-day revocation deletes the row, so capture its identity first.
                audit_team_revocation(request, grant)
                access.revoke(grant)
                return Response(status=status.HTTP_204_NO_CONTENT)
            access.revoke(grant)
            removed_account = cancel_unused_invitation(user)
            _audit(
                request, zev, action_type="zev_access.revoke", user=user if not removed_account else None,
                summary=f"Revoked {display}'s access to {zev.name}.",
                metadata={"email": display, "removed_unaccepted_account": removed_account},
            )
        if not removed_account:
            access.invalidate(user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ZevAccessResendInvitationView(_ZevAccessBase):
    """``POST``: send a fresh invitation link to an account that has not accepted yet."""

    def post(self, request, zev_id, pk):
        zev = self.visible_zev(request, zev_id)
        refusal = self.refuse_write(request, zev, action_type="zev_access.resend_invitation")
        if refusal is not None:
            return refusal
        grant = self.grant_in(zev, pk)
        if grant.team_id:
            raise Http404
        with transaction.atomic():
            user = get_object_or_404(User.objects.locked(), pk=grant.user_id)
            grant = self.grant_in(zev, pk)
            grant.user = user
            access.refresh_write_access(request.user, zev)
            refusal = self.refuse_write(request, zev, action_type="zev_access.resend_invitation")
            if refusal is not None:
                return refusal
            if not is_pending_invitation(user) or (grant.valid_to is not None and grant.valid_to < timezone.localdate()):
                return Response({"detail": "This grant no longer has a pending invitation."},
                                status=status.HTTP_400_BAD_REQUEST)
            token = issue_invitation(user)
        email_sent = True
        try:
            send_invitation(zev, grant, token)
        except Exception as exc:  # noqa: BLE001
            logger.error(Event.ACCESS_EMAIL_FAILED, extra={"exception_class": type(exc)})
            email_sent = False
        _audit(
            request, zev, action_type="zev_access.resend_invitation", grant=grant,
            summary=f"Resent the invitation to {grant.user.email} for {zev.name}.",
            event_status=AuditEventStatus.SUCCESS if email_sent else AuditEventStatus.FAILED,
            metadata={"email_sent": email_sent},
        )
        return Response({"email_sent": email_sent}, status=status.HTTP_202_ACCEPTED)
