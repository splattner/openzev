"""Cross-ZEV teams. Team administration never confers community authority."""

import logging
from contextlib import contextmanager

from django.conf import settings
from django.core.mail import EmailMessage
from django.db import IntegrityError, transaction
from django.db.models import F, Prefetch, Q, prefetch_related_objects
from django.shortcuts import get_object_or_404
from django.utils import timezone, translation
from django.utils.translation.trans_real import parse_accept_lang_header
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.emails import request_language, team_membership_notice
from accounts.models import EmailVerificationToken, User
from config.safe_format import render_with_fallback
from allocation.validity import active_on
from audit.models import AuditActionCategory, AuditEventStatus
from audit.services import record_audit_event

from . import access
from .models import MANAGING_ROLES, Team, TeamAccessOffer, TeamMembership, Zev, ZevAccessGrant, ZevPartyRole
from .services import (
    account_for_email, build_unique_username, has_independent_login_credentials, is_pending_invitation,
    issue_invitation, requires_independent_login,
)
from .team_access import AccessConflict, accept_offer, account_summary, audit_offer, offer_data, roster_rows, team_summary
from .views_access import _ZevAccessBase, audit_team_revocation, cancel_unused_invitation

logger = logging.getLogger(__name__)
Role = TeamMembership.Role


class TeamInput(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    admin_email = serializers.EmailField()


class RenameInput(serializers.Serializer):
    name = serializers.CharField(max_length=120)


class RoleInput(serializers.Serializer):
    role = serializers.ChoiceField(choices=Role.choices)


class MemberInput(serializers.Serializer):
    email = serializers.EmailField()
    role = serializers.ChoiceField(choices=Role.choices, default=Role.MEMBER)


def _visible(actor):
    teams = Team.objects.filter(retired_at=None)
    if actor.is_admin:
        return teams
    return teams.filter(memberships__user=actor).annotate(
        membership_id=F("memberships__id"), membership_role=F("memberships__role"),
    )


def _can_edit(actor, team, *, removing=None):
    allowed = Q(role=Role.ADMIN)
    if removing is not None:
        allowed |= Q(pk=removing)
    return actor.is_admin or team.memberships.filter(allowed, user=actor).exists()


def _member_data(member):
    return {"id": str(member.pk), "role": member.role, "active": member.user.is_active,
            "user": account_summary(member.user)}


def _community_data(team):
    today = timezone.localdate()
    communities = {}

    def community(zev):
        return communities.setdefault(zev.pk, {
            "zev": str(zev.pk), "name": zev.name, "is_disabled": zev.is_disabled,
            "grant": None, "links": [], "offer": None,
        })

    for grant in team.zev_grants.all():
        if not grant.valid_to or grant.valid_to >= today:
            community(grant.zev)["grant"] = {
                "role": grant.role, "valid_from": grant.valid_from, "valid_to": grant.valid_to,
            }
    for party in team.parties.all():
        roles = [r.role for r in party.roles.all() if r.role in MANAGING_ROLES
                 and r.valid_from <= today and (not r.valid_to or r.valid_to >= today)]
        community(party.zev)["links"].append({"name": party.display_name, "roles": roles})
    for offer in team.offers.all():
        if offer.expires_on >= today:
            community(offer.zev)["offer"] = {**offer_data(offer), "requester": offer.requested_by.email}
    return sorted(communities.values(), key=lambda row: row["name"])


def _team_data(actor, team):
    editable = actor.is_admin or team.membership_role == Role.ADMIN
    data = {**team_summary(team), "can_edit": editable}
    if not actor.is_admin:
        data["membership_id"] = str(team.membership_id)
    if editable:
        members = team.roster if hasattr(team, "roster") else roster_rows().filter(team=team)
        data["members"] = [_member_data(m) for m in members]
        data["communities"] = _community_data(team)
    return data


def _audit(request, team, action, *, member=None, event_status=AuditEventStatus.SUCCESS, **metadata):
    if member:
        metadata.update(user_id=member.user_id, role=member.role)
    description = {
        "team.create": "Created team", "team.rename": "Renamed team", "team.delete": "Deleted team",
        "team.add": "Added a member to", "team.invite": "Invited a member to",
        "team.change_role": "Changed a member’s role in", "team.remove": "Removed a member from",
        "team.resend_invitation": "Resent an invitation to", "team.delivery": "Failed to send membership email for",
    }[action]
    event = dict(
        request=request, action_category=AuditActionCategory.GOVERNANCE, action_type=action,
        target_type="zev.TeamMembership" if member else "zev.Team",
        target_id=str(member.pk if member else team.pk), target_display=team.name,
        summary=f"{description} {team.name}.", status=event_status,
        metadata={"team": team_summary(team), **metadata},
    )
    # One instance event, plus a scoped trace only where the team has access
    # today. Never include mail content, other communities or the whole roster.
    record_audit_event(**event)
    today = timezone.localdate()
    zevs = set(active_on(team.zev_grants.all(), today).values_list("zev_id", flat=True))
    roles = ZevPartyRole.objects.filter(party__team=team, role__in=MANAGING_ROLES)
    zevs.update(active_on(roles, today).values_list("zev_id", flat=True))
    for zev in Zev.objects.filter(pk__in=zevs):
        record_audit_event(**event, zev=zev)


def _affected(team):
    return (set(team.zev_grants.values_list("zev_id", flat=True))
            | set(team.parties.values_list("zev_id", flat=True)))


@contextmanager
def _write(actor, team_id, *, platform=False, check_managers=False, removing=None):
    """Lock ZEVs in canonical order, then the team. A grant or party link
    created during discovery may require additional locks: retry from scratch."""
    team = get_object_or_404(_visible(actor), pk=team_id)
    if not _can_edit(actor, team, removing=removing) or (platform and not actor.is_admin):
        raise PermissionDenied()
    zevs = _affected(team) if check_managers else set()
    try:
        with access.keeping_a_manager(*zevs) if check_managers else transaction.atomic():
            team = get_object_or_404(Team.objects.select_for_update(), pk=team_id, retired_at=None)
            if check_managers and not _affected(team) <= zevs:
                raise AccessConflict()
            _authorize(actor, team, platform=platform, removing=removing)
            yield team
    except access.NoManagerLeft as exc:
        raise serializers.ValidationError({"detail": access.NO_MANAGER_LEFT}) from exc


def _authorize(actor, team, *, platform=False, removing=None):
    access.refresh_write_access(actor)
    if not _can_edit(actor, team, removing=removing) or (platform and not actor.is_admin):
        raise PermissionDenied()


def _keep_admin(team):
    if not team.memberships.filter(role=Role.ADMIN, user__is_active=True).exists():
        raise serializers.ValidationError({"role": "A team needs at least one active admin."})


def _invitation(team, member, token, language):
    from invoices.models import TEAM_INVITATION_DEFAULTS, EmailTemplate

    defaults = TEAM_INVITATION_DEFAULTS.get(language, TEAM_INVITATION_DEFAULTS["en"])
    override = EmailTemplate.objects.filter(template_key="team_invitation").first()
    context = {
        "team_name": team.name,
        "link_url": f"{settings.FRONTEND_URL.rstrip('/')}/verify-email?token={token.token}",
        "valid_days": EmailVerificationToken.LIFETIMES[EmailVerificationToken.Purpose.INVITATION].days,
    }

    def render(key):
        return render_with_fallback(
            getattr(override, key, defaults[key]), defaults[key], context,
            on_error=lambda _exc: logger.warning("Invalid team invitation template. Using default."),
        )

    return EmailMessage(
        subject=render("subject"), body=render("body"),
        from_email=settings.DEFAULT_FROM_EMAIL, to=[member.user.email],
    )


def _team_language(request):
    # Django has no Romansh catalog. Respect the same cookie and header priorities
    # for team mail without changing language negotiation elsewhere in the API.
    cookie = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME)
    if cookie:
        if cookie.lower() in ("rm", "rm-ch"):
            return "rm"
        try:
            return translation.get_supported_language_variant(cookie).split("-")[0]
        except LookupError:
            pass
    for code, quality in parse_accept_lang_header(request.headers.get("Accept-Language", "")):
        if code == "*":
            break
        if code in ("rm", "rm-ch") and quality:
            return "rm"
        try:
            return translation.get_supported_language_variant(code).split("-")[0]
        except LookupError:
            continue
    return request_language(request)


def _deliver(request, team, member, token=None, *, first_access=False):
    try:
        language = _team_language(request)
        if token:
            message = _invitation(team, member, token, language)
        else:
            message = team_membership_notice(member.user.email, team.name, language, first_access=first_access)
        if message.send(fail_silently=False):
            return True
        logger.error("No email delivered for membership %s", member.pk)
    except Exception:
        logger.error("Could not send email for membership %s", member.pk)
    # Membership and invitation are already durable. Never encourage a second rotation.
    try:
        with transaction.atomic():
            _audit(request, team, "team.delivery", member=member, event_status=AuditEventStatus.FAILED)
    except Exception:
        logger.exception("Could not audit email failure for membership %s", member.pk)
    return False


class TeamBase(APIView):
    permission_classes = [IsAuthenticated]


class TeamList(TeamBase):
    def get(self, request):
        teams = _visible(request.user)
        editable = [team for team in teams if request.user.is_admin or team.membership_role == Role.ADMIN]
        prefetch_related_objects(
            editable, Prefetch("memberships", queryset=roster_rows(), to_attr="roster"),
            Prefetch("offers", queryset=TeamAccessOffer.objects.filter(
                expires_on__gte=timezone.localdate()).select_related("zev", "requested_by")),
            Prefetch("zev_grants", queryset=ZevAccessGrant.objects.exclude(
                valid_to__lt=timezone.localdate()).select_related("zev")),
            "parties__zev", "parties__roles",
        )
        return Response([_team_data(request.user, team) for team in teams])

    def post(self, request):
        if not request.user.is_admin:
            raise PermissionDenied()
        payload = TeamInput(data=request.data)
        payload.is_valid(raise_exception=True)
        with transaction.atomic():
            admin = account_for_email(payload.validated_data["admin_email"], lock=True)
            access.refresh_write_access(request.user)
            if not request.user.is_admin:
                raise PermissionDenied()
            if not admin or admin.is_admin or not admin.is_active or not has_independent_login_credentials(admin):
                raise serializers.ValidationError({"admin_email": "Choose an active non-admin with an independent login."})
            team = Team.objects.create(name=payload.validated_data["name"], created_by=request.user)
            first_access = not admin.independent_login_required
            member = TeamMembership.objects.create(team=team, user=admin, role=Role.ADMIN)
            _audit(request, team, "team.create")
            _audit(request, team, "team.add", member=member)
            data = _team_data(request.user, team)
        data["email_sent"] = _deliver(request, team, member, first_access=first_access)
        return Response(data, status=201)


def _end_access(request, team, *, zev=None):
    """All related ZEVs and the team are locked by the caller."""
    scope = {"zev": zev} if zev else {}
    grants = team.zev_grants.filter(**scope).exclude(valid_to__lt=timezone.localdate()).select_related("zev")
    parties = team.parties.filter(**scope).select_for_update().order_by("pk")
    if zev and not grants and not parties:
        raise AccessConflict()
    for grant in grants:
        audit_team_revocation(request, grant)
        access.revoke(grant)
    for party in parties:
        record_audit_event(
            request=request, zev=zev or party.zev, target=party, target_type="zev.Party", action_type="party.update",
            action_category=AuditActionCategory.GOVERNANCE, summary="Removed team link.",
            changes={"team": {"before": str(team.pk), "after": None}},
        )
        party.team = None
        party.save(update_fields=["team", "updated_at"])
    for offer in team.offers.filter(**scope).select_related("zev"):
        audit_offer(request, offer, "team.decline")
        offer.delete()


class TeamDetail(TeamBase):
    def get(self, request, team_id):
        return Response(_team_data(request.user, get_object_or_404(_visible(request.user), pk=team_id)))

    def patch(self, request, team_id):
        with _write(request.user, team_id, platform=True) as team:
            before = team.name
            payload = RenameInput(data=request.data)
            payload.is_valid(raise_exception=True)
            team.name = payload.validated_data["name"]
            team.save(update_fields=["name"])
            _audit(request, team, "team.rename", previous_name=before)
            return Response(_team_data(request.user, team))

    def delete(self, request, team_id):
        with _write(request.user, team_id, platform=True, check_managers=True) as team:
            pending = list(User.objects.locked().filter(team_memberships__team=team, is_active=False).order_by("pk"))
            _authorize(request.user, team, platform=True)
            _audit(request, team, "team.delete")
            _end_access(request, team)
            team.memberships.all().delete()
            if team.zev_grants.exists():
                team.retired_at = timezone.now()
                team.save(update_fields=["retired_at"])
            else:
                team.delete()
            for user in pending:
                cancel_unused_invitation(user)
        return Response(status=204)


class MemberList(TeamBase):
    def get(self, request, team_id):
        team = get_object_or_404(_visible(request.user), pk=team_id)
        if not _can_edit(request.user, team):
            raise PermissionDenied()
        return Response(_team_data(request.user, team)["members"])

    def post(self, request, team_id):
        payload = MemberInput(data=request.data)
        payload.is_valid(raise_exception=True)
        email = payload.validated_data["email"]
        with _write(request.user, team_id, check_managers=True) as team:
            account = account_for_email(email, lock=True)
            _authorize(request.user, team)
            if account and (account.is_admin or not account.is_active or team.memberships.filter(user=account).exists()):
                raise serializers.ValidationError({"email": "Use an active, independent account or a new email address."})
            token = None
            if account is None:
                try:
                    with transaction.atomic():
                        account = User.objects.create_user(
                            username=build_unique_username(first_name="", last_name="", email=email, fallback="user"),
                            email=email, is_active=False,
                        )
                except IntegrityError as exc:
                    raise serializers.ValidationError({"email": "Account changed. Try again."}) from exc
                token = issue_invitation(account)
            elif not has_independent_login_credentials(account):
                # A team admin has no authority over an existing passwordless
                # account, even if they manage one of its participant rows.
                if not request.user.is_admin or requires_independent_login(account):
                    raise PermissionDenied("An independent login is required for this account.")
                account.is_active = False
                account.save(update_fields=["is_active"])
                token = issue_invitation(account)
            first_access = not account.independent_login_required
            member = TeamMembership.objects.create(team=team, user=account, role=payload.validated_data["role"])
            _audit(request, team, "team.invite" if token else "team.add", member=member)
            data = _member_data(member)
        data["email_sent"] = _deliver(request, team, member, token, first_access=first_access)
        return Response(data, status=201)


def _locked_member(actor, team, pk, *, removing=False):
    member = get_object_or_404(team.memberships, pk=pk)
    member.user = get_object_or_404(User.objects.locked(), pk=member.user_id)
    _authorize(actor, team, removing=pk if removing else None)
    return member


class MemberDetail(TeamBase):
    def get(self, request, team_id, pk):
        team = get_object_or_404(_visible(request.user), pk=team_id)
        if not _can_edit(request.user, team):
            raise PermissionDenied()
        return Response(_member_data(get_object_or_404(team.memberships.select_related("user"), pk=pk)))

    def patch(self, request, team_id, pk):
        with _write(request.user, team_id) as team:
            member = _locked_member(request.user, team, pk)
            before = member.role
            payload = RoleInput(data=request.data)
            payload.is_valid(raise_exception=True)
            member.role = payload.validated_data["role"]
            member.save(update_fields=["role"])
            _keep_admin(team)
            _audit(request, team, "team.change_role", member=member, previous_role=before)
            return Response(_member_data(member))

    def delete(self, request, team_id, pk):
        with _write(request.user, team_id, check_managers=True, removing=pk) as team:
            member = _locked_member(request.user, team, pk, removing=True)
            _audit(request, team, "team.remove", member=member)
            member.delete()
            _keep_admin(team)
            cancel_unused_invitation(member.user)
        return Response(status=204)


class ResendInvitation(TeamBase):
    def post(self, request, team_id, pk):
        with _write(request.user, team_id) as team:
            member = _locked_member(request.user, team, pk)
            if not is_pending_invitation(member.user):
                raise serializers.ValidationError({"detail": "This invitation is no longer pending."})
            token = issue_invitation(member.user)
            _audit(request, team, "team.resend_invitation", member=member)
        return Response({"email_sent": _deliver(request, team, member, token)}, status=202)


class CommunityOffers(_ZevAccessBase):
    def get(self, request, zev_id):
        zev = self.visible_zev(request, zev_id)
        if not access.can_manage(request.user, zev):
            raise PermissionDenied()
        rows = zev.team_offers.filter(expires_on__gte=timezone.localdate()).order_by("pk")
        return Response([offer_data(row) for row in rows])


class OfferDetail(TeamBase):
    @transaction.atomic
    def post(self, request, team_id, pk):
        team = get_object_or_404(_visible(request.user), pk=team_id)
        row = get_object_or_404(team.offers, pk=pk)
        access.lock_zevs(row.zev_id)
        team = get_object_or_404(Team.objects.select_for_update(), pk=team_id, retired_at=None)
        row = get_object_or_404(team.offers.select_related("zev"), pk=pk)
        accept_offer(request, row)
        return Response(status=204)

    @transaction.atomic
    def delete(self, request, team_id, pk):
        row = get_object_or_404(TeamAccessOffer, pk=pk, team_id=team_id)
        if not _can_edit(request.user, row.team) and not access.can_manage(request.user, row.zev):
            raise PermissionDenied()
        access.lock_zevs(row.zev_id)
        team = get_object_or_404(Team.objects.select_for_update(), pk=team_id)
        row = get_object_or_404(team.offers.select_related("zev"), pk=pk)
        access.refresh_write_access(request.user, row.zev)
        if not _can_edit(request.user, team) and not access.can_manage(request.user, row.zev):
            raise PermissionDenied()
        audit_offer(request, row, "team.decline")
        row.delete()
        return Response(status=204)


class TeamCommunity(TeamBase):
    """Either side may end all access. A team admin only needs roster authority."""

    def delete(self, request, team_id, zev_id):
        actor = request.user
        if not access.can_manage(actor, zev_id) and not TeamMembership.objects.filter(
            team_id=team_id, user=actor, role=Role.ADMIN,
        ).exists():
            raise PermissionDenied()
        team = get_object_or_404(Team, pk=team_id, retired_at=None)
        if not (team.zev_grants.filter(zev_id=zev_id).exclude(valid_to__lt=timezone.localdate()).exists()
                or team.parties.filter(zev_id=zev_id).exists()):
            raise AccessConflict()
        try:
            with access.keeping_a_manager(zev_id):
                team = get_object_or_404(Team.objects.select_for_update(), pk=team_id, retired_at=None)
                zev = get_object_or_404(Zev, pk=zev_id)
                access.refresh_write_access(actor, zev)
                if not _can_edit(actor, team) and not access.can_manage(actor, zev):
                    raise PermissionDenied()
                if zev.is_disabled and not actor.is_admin:
                    raise PermissionDenied()
                event = dict(
                    request=request, action_category=AuditActionCategory.GOVERNANCE, action_type="team.disconnect",
                    target_type="zev.Team", target_id=str(team.pk), target_display=team.name,
                    summary="Ended team access.", metadata={"team_id": str(team.pk), "zev_id": str(zev.pk)},
                )
                record_audit_event(**event)
                record_audit_event(**event, zev=zev)
                _end_access(request, team, zev=zev)
        except access.NoManagerLeft as exc:
            raise serializers.ValidationError({"detail": access.NO_MANAGER_LEFT}) from exc
        return Response(status=204)
