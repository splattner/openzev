"""Shared roster projection and the consent boundary for ZEV writers."""

from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import APIException, PermissionDenied

from accounts.models import User
from audit.models import AuditActionCategory
from audit.services import record_audit_event

from . import access
from .models import Party, PartyKind, TeamMembership, ZevAccessGrant, ZevAccessRole
from .services import is_pending_invitation


def roster_rows():
    return TeamMembership.objects.select_related("user").order_by("user__email")


def account_summary(user) -> dict:
    return {
        "id": user.pk,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "pending_invitation": is_pending_invitation(user),
    }


def team_summary(team, *, roster=False):
    data = {"id": str(team.pk), "name": team.name}
    if roster:
        rows = team.roster if hasattr(team, "roster") else roster_rows().filter(team=team)
        data["members"] = [account_summary(member.user) for member in rows]
    return data


class AccessConflict(APIException):
    status_code = 409
    default_detail = "Team access changed. Refresh and try again."


def offer_data(offer):
    return {
        "id": str(offer.pk), "team": str(offer.team_id), "role": offer.role,
        "valid_from": offer.valid_from.isoformat() if offer.valid_from else None,
        "valid_to": offer.valid_to.isoformat() if offer.valid_to else None,
        "expires_on": offer.expires_on.isoformat(),
        "organisation": str(offer.organisation_id) if offer.organisation_id else None,
        "organisation_name": offer.organisation_name,
        "replaces": str(offer.replaces_id) if offer.replaces_id else None,
    }


def audit_offer(request, offer, action):
    event = dict(
        request=request, action_category=AuditActionCategory.GOVERNANCE, action_type=action,
        target_type="zev.TeamAccessOffer", target_id=str(offer.pk), target_display=str(offer.team_id),
        summary={
            "team.offer": "Offered team access.",
            "team.accept": "Accepted team access.",
            "team.decline": "Closed a team access offer.",
        }[action],
        metadata={**offer_data(offer), "zev_id": str(offer.zev_id), "requested_by": offer.requested_by_id},
    )
    record_audit_event(**event)
    record_audit_event(**event, zev=offer.zev)


def offer_access(request, zev, team, role, valid_to, *, grant=None, organisation=None, start_now=False):
    """Called with ZEV and team locked. Never mutate an existing offer in place."""
    today = timezone.localdate()
    pending = team.offers.filter(zev=zev)
    pending.filter(expires_on__lt=today).delete()
    if pending.exists():
        raise serializers.ValidationError({"team": "There is already an offer for this team."})
    expires = today + timedelta(days=6)
    if valid_to:
        expires = min(expires, valid_to)
    if grant and grant.valid_to:
        expires = min(expires, grant.valid_to)
    if start_now:
        expires = min(expires, grant.valid_from - timedelta(days=1))
    offer = team.offers.create(
        zev=zev, requested_by=request.user, role=role, valid_to=valid_to, expires_on=expires,
        valid_from=grant.valid_from if grant and grant.valid_from > today and not start_now else None,
        replaces_id=grant.pk if grant else None,
        organisation_id=organisation.pk if organisation else None,
        organisation_name=organisation.display_name if organisation else "",
    )
    audit_offer(request, offer, "team.offer")
    return {"offer": offer_data(offer)}


def cancel_replacement(request, grant):
    for offer in grant.team.offers.filter(zev=grant.zev, replaces_id=grant.pk):
        audit_offer(request, offer, "team.decline")
        offer.delete()


def available_organisation(zev, pk):
    return Party.available().select_for_update().filter(
        zev=zev, pk=pk, kind=PartyKind.ORGANISATION, team=None,
    ).first()


def accept_offer(request, offer):
    """Recheck both authorities and the original target after all lock waits."""
    party = available_organisation(offer.zev, offer.organisation_id) if offer.organisation_id else None
    users = {u.pk: u for u in User.objects.locked().filter(
        pk__in=[offer.requested_by_id, request.user.pk],
    ).order_by("pk")}
    actor, manager = request.user, users.get(offer.requested_by_id)
    access.refresh_write_access(actor, offer.zev)
    if offer.zev.is_disabled or not offer.team.memberships.filter(user=actor, role="admin").exists():
        raise PermissionDenied()
    today = timezone.localdate()
    if (offer.expires_on < today or not manager or not manager.is_active
            or not access.can_manage(manager, offer.zev)):
        raise AccessConflict()
    audit_offer(request, offer, "team.accept")
    event = dict(request=request, zev=offer.zev, action_category=AuditActionCategory.GOVERNANCE,
                 metadata={"offer": str(offer.pk), "requested_by": manager.pk, "team": team_summary(offer.team)})
    if offer.organisation_id:
        if not party or party.display_name != offer.organisation_name or offer.role != ZevAccessRole.MANAGER:
            raise AccessConflict()
        party.team = offer.team
        party.save(update_fields=["team", "updated_at"])
        record_audit_event(
            **event, target=party, target_type="zev.Party", action_type="party.update",
            summary="Linked team to organisation.", changes={"team": {"before": None, "after": str(offer.team_id)}},
        )
    else:
        prior = offer.team.zev_grants.filter(zev=offer.zev).exclude(valid_to__lt=today).first()
        if (prior.pk if prior else None) != offer.replaces_id:
            raise AccessConflict()
        before = {key: getattr(prior, key, None) for key in ("role", "valid_from", "valid_to")}
        if prior and prior.role == offer.role:
            # Extending a grant keeps its original start and history.
            grant = prior
            if not offer.valid_from and grant.valid_from > today:
                grant.valid_from = today
            grant.valid_to = offer.valid_to
            grant.save(update_fields=["valid_from", "valid_to", "updated_at"])
        else:
            if prior:
                access.revoke(prior)
            grant = ZevAccessGrant.objects.create(
                zev=offer.zev, team=offer.team, role=offer.role, granted_by=manager,
                valid_from=max(today, offer.valid_from or today), valid_to=offer.valid_to,
            )
        record_audit_event(
            **event, target=grant, target_type="zev.ZevAccessGrant",
            action_type="zev_access.change" if prior else "zev_access.grant",
            summary=f"Granted {offer.team.name} {offer.role} access.",
            changes={key: {"before": value, "after": getattr(grant, key)}
                     for key, value in before.items() if value != getattr(grant, key)},
        )
    offer.delete()
