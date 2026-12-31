"""User creation and authentication helpers shared across the test suite.

The project authenticates with JWT delivered via httpOnly cookies, but
``CookieJWTAuthentication`` also accepts a standard ``Authorization: Bearer``
header. For tests we mint a token directly and set the header on the client,
which avoids an extra HTTP round-trip through the login endpoint.
"""

from __future__ import annotations

import re
from contextlib import contextmanager
from unittest.mock import patch

from django.core import mail
from django.http import HttpResponse
from django.test import override_settings
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.api_keys import hash_secret
from accounts.cookies import set_oauth_exchange_cookie
from accounts.jwt_utils import SESSION_CLAIM
from accounts.models import User, UserRole, VatRate
from config.client_ip import trusted_proxy_networks
from zev.access import bump_generation, grant_manager
from zev.models import Participant, Zev


def delivered_token(row) -> str:
    """Read the delivered sign-in or verification link, checking its stored digest."""
    for message in reversed(mail.outbox):
        for value in re.findall(r"/(?:verify-email|signin/)#token=([A-Za-z0-9_-]+)", message.body):
            if hash_secret(value) == row.token_hash:
                return value
    raise AssertionError("No matching link in the mail outbox.")


def make_user(
    username: str, role: str = UserRole.USER, password: str = "pass1234", *, may_create_zev: bool = False,
) -> User:
    """Create a user with a platform role and an ``@example.com`` address.

    Use ``testing.factories`` for related records such as ZEVs and participants.
    """
    return User.objects.create_user(
        username=username, email=f"{username}@example.com", password=password, role=role,
        may_create_zev=may_create_zev,
    )


def create_managed_zev(*, owner=None, **fields) -> Zev:
    """Create a ZEV and, when ``owner`` is given, make that account its manager.

    The ZEV's owner account is gone (#761); creating a ZEV for someone is a ZEV
    plus a manager grant, as the wizard, self-setup and import do.
    """
    zev = Zev.objects.create(**fields)
    if owner is not None:
        grant_manager(zev, owner)
        owner.refresh_from_db(fields=["session_version", "independent_login_required"])
    return zev


def zev_manager(zev):
    """The account managing ``zev`` — its earliest open manager grant, else the
    first account managing through the issuer or representative role (what the
    wizard and self-setup create). What tests used to reach as ``zev.owner``."""
    from zev import access
    from zev.models import ZevAccessGrant, ZevAccessRole

    grant = (
        ZevAccessGrant.objects.filter(zev=zev, role=ZevAccessRole.MANAGER, valid_to__isnull=True)
        .select_related("user").order_by("valid_from", "created_at").first()
    )
    if grant:
        return grant.user
    managers = access.role_managers(zev)
    return managers[0][0] if managers else None


@contextmanager
def invalidate_during_grant_lookup(invalidate=bump_generation):
    """Invalidate the access cache between the grant and role queries."""
    from zev.access import role_holdings

    def lookup(user, day=None):
        invalidate()
        return role_holdings(user, day)

    with patch("zev.access.role_holdings", side_effect=lookup) as roles:
        yield
        roles.assert_called()


def make_named_participant(zev, name, valid_from, valid_to=None) -> Participant:
    """Create a participant, splitting ``name`` like ``"Alice Muster"``.

    The email is derived from the full name, matching the fixture builder that
    was previously duplicated across the allocation and invoice test modules.
    """
    first, last = name.split(" ", 1)
    return Participant.objects.create(
        zev=zev,
        first_name=first,
        last_name=last,
        email=f"{name.replace(' ', '').lower()}@example.com",
        valid_from=valid_from,
        valid_to=valid_to,
    )


def authenticate(client, user) -> None:
    """Authenticate ``client`` as ``user`` via a Bearer token.

    Mirrors the production ``CookieJWTAuthentication`` header fallback so test
    clients can authenticate without driving the full cookie-based login flow.
    """
    user.refresh_from_db(fields=["session_version"])
    refresh = RefreshToken.for_user(user)
    # As production issuance does (accounts.jwt_utils.add_custom_claims), so a
    # test that signs the account out and authenticates again gets a token that
    # is valid under the new session version.
    refresh[SESSION_CLAIM] = user.session_version
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")


def bind_oauth_exchange(client, code: str) -> None:
    """Give a synthetic exchange code the same browser proof as a completed callback."""
    response = HttpResponse()
    set_oauth_exchange_cookie(response, code, max_age=60)
    client.cookies.update(response.cookies)


def clear_vat_rates() -> None:
    """Start from an empty VAT table.

    Migration 0015 installs an open-ended 8.1% default that overlaps custom
    fixtures, so test classes owning their VAT history clear it first. Tests
    that need a rate must create it: an earlier transactional test on the same
    worker may have flushed the seeded rows.
    """
    VatRate.objects.all().delete()


@contextmanager
def trusted_proxies(num_proxies, cidrs="127.0.0.1,10.0.0.1"):
    """Use the same trust boundary as production without changing DRF rates."""
    with override_settings(
        NUM_PROXIES=num_proxies,
        TRUSTED_PROXY_CIDRS=trusted_proxy_networks(cidrs, num_proxies),
        SECURE_PROXY_SSL_HEADER=("openzev.forwarded_proto", "https") if num_proxies else None,
    ):
        yield
