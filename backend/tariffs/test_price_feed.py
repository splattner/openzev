"""Public contract, isolation and pricing of the external tariff feed (#1023)."""
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.jwt_utils import make_jwt_for_user
from accounts.models import FeatureFlag, VatRate
from allocation.validity import period_start_dt
from analytics.testing import Community
from audit.models import AuditEvent
from invoices.tariff_progression import build_progression
from tariffs.dynamic.models import DynamicPricePoint
from tariffs.models import BillingMode, EnergyType, PriceFeedToken, Tariff, TariffCategory
from tariffs.price_feed.tokens import PriceFeedThrottle
from testing import factories
from testing.reauth import sensitive
from testing.feed_in import feed_in_tariff, make_premium_sources, make_source
from testing.helpers import authenticate, clear_vat_rates, make_user
from zev.access import grant_manager
from zev.models import Participant, VatMode, Zev, ZevAccessGrant, ZevAccessRole

pytestmark = pytest.mark.django_db
ROOT = "/api/v1/price-feed/"
TOKENS = ROOT + "tokens/"
CURRENT = ROOT + "current/"
SERIES = ROOT + "series/"
COMPLETE = "X-Price-Feed-Complete"
ME = "/api/v1/auth/me/credentials/"
NOW = datetime(2026, 6, 10, 10, 7, tzinfo=UTC)


@pytest.fixture
def community():
    FeatureFlag.objects.update_or_create(
        name=FeatureFlag.PRICE_FEED_ENABLED, defaults={"enabled": True, "follows_default": False},
    )
    return Community()


def session(user):
    client = APIClient()
    authenticate(client, user)
    return client


def bearer(secret):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {secret}")
    return client


def issue(user, zev, **options):
    return session(user).post(TOKENS, {"name": "Charger", "zev": str(zev.pk), **options}, format="json")


@pytest.fixture
def issued(community):
    response = issue(community.alice_user, community.zev, participant=str(community.alice.pk))
    assert response.status_code == 201 and "no-store" in response["Cache-Control"]
    return response.json()


@pytest.fixture
def feed(issued):
    with patch("tariffs.price_feed.views.timezone") as clock:
        clock.now.return_value = NOW
        yield bearer(issued["token"])


def tariff(zev, price=None, component="grid", **kwargs):
    row = factories.TariffFactory(
        zev=zev, energy_type=component, valid_from=kwargs.pop("valid_from", date(2025, 1, 1)), **kwargs,
    )
    if price is not None:
        factories.TariffPeriodFactory(tariff=row, price_chf_per_kwh=Decimal(price))
    return row


def point(source, start, end, price):
    DynamicPricePoint.objects.create(source=source, valid_from=start, valid_to=end, price_chf_per_kwh=Decimal(price))


def window(client, start, end, **params):
    return client.get(SERIES, {"from": start, "to": end, **params})


def test_cutover_keeps_existing_price_only_feed_but_gates_new_issuance(community, settings):
    old = bearer(issue(community.manager, community.zev).json()["token"])
    settings.PRIVILEGED_MFA_ENFORCE_AT = None
    assert old.get(SERIES).status_code == 200
    assert old.get("/api/v1/analytics/series/").status_code == 401
    assert issue(community.manager, community.zev).status_code == 403


def test_one_time_secret_and_last_use(issued, feed):
    token = PriceFeedToken.objects.get(pk=issued["id"])
    assert issued["token"].startswith(f"ozp_{token.prefix}_")
    assert token.hashed_key not in str(issued) and token.expires_at > timezone.now()
    assert feed.get(SERIES).status_code == 200
    token.refresh_from_db()
    assert token.last_used_at


def test_inventory_does_not_disclose_participant_or_secret(community, issued):
    user = session(community.alice_user)
    assert user.get(TOKENS).status_code == 405
    inventory = user.get(ME).json()
    assert inventory["can_create"]["price_feed"]
    admin = session(factories.AdminFactory())
    overview = admin.get("/api/v1/auth/credentials/", {"kind": "price_feed"}).json()
    assert overview["credentials"][0]["owner"]["id"] == community.alice_user.pk
    for data in (inventory, overview):
        row = data["credentials"][0]
        assert row["prefix"] == f"ozp_{issued['prefix']}"
        assert row["scope"]["participant"] is None and row["scope"]["participant_name"] is None
        assert issued["token"] not in str(data) and PriceFeedToken.objects.get().hashed_key not in str(data)


def test_only_creator_or_admin_can_revoke(community, issued, feed):
    detail = f"{TOKENS}{issued['id']}/"
    assert session(community.manager).delete(detail).status_code == 404
    assert session(factories.AdminFactory()).delete(detail).status_code == 204
    assert feed.get(SERIES).status_code == 401
    assert session(community.alice_user).get(ME).json()["credentials"] == []


def test_audit_omits_credentials(community, issued):
    token = PriceFeedToken.objects.get(pk=issued["id"])
    assert session(community.alice_user).delete(f"{TOKENS}{token.pk}/").status_code == 204
    for action in ("create", "revoke"):
        event = AuditEvent.objects.get(action_type=f"price_feed_token.{action}")
        assert event.target_id == str(token.pk) and event.zev_id == community.zev.pk
        assert issued["token"] not in event.summary + str(event.metadata_json)
        assert token.hashed_key not in str(event.metadata_json)


@pytest.mark.parametrize("analytics", [False, True])
def test_admin_without_memberships_can_issue_for_any_enabled_community(community, analytics):
    FeatureFlag.objects.update_or_create(
        name=FeatureFlag.ANALYTICS_TOKENS_ENABLED, defaults={"enabled": analytics, "follows_default": False},
    )
    admin = factories.AdminFactory()
    flags = session(admin).get(ME).json()["can_create"]
    assert flags["price_feed"] and flags["analytics"] is analytics
    assert issue(admin, community.zev).status_code == 201


def test_model_rejects_another_participants_link(community):
    token = PriceFeedToken(zev=community.zev, created_by=community.alice_user, participant=community.bob)
    with pytest.raises(ValidationError, match="participant"):
        token.clean()


def test_scope_is_checked_at_creation(community):
    other = Community("b")
    user = community.alice_user
    assert issue(user, community.zev).status_code == 400
    assert issue(user, community.zev, participant=str(community.bob.pk)).status_code == 400
    assert issue(user, other.zev, participant=str(community.alice.pk)).status_code == 400
    assert issue(community.manager, other.zev).status_code == 400
    assert issue(make_user("outsider"), community.zev).status_code == 400
    assert issue(community.manager, community.zev, expires_at=NOW.replace(year=2000)).status_code == 400
    assert not PriceFeedToken.objects.exists()


def test_no_other_credential_can_read_or_issue(community, feed, issued):
    for path in [TOKENS, ME, "/api/v1/metering/readings/", "/api/v1/analytics/series/", "/api/v1/tariffs/tariffs/"]:
        assert feed.get(path).status_code == 401
    assert feed.post(TOKENS, {}, format="json").status_code == 401
    assert feed.post(SERIES).status_code == 405
    assert session(community.manager).get(CURRENT).status_code == 401
    assert APIClient().get(SERIES).status_code == 401
    assert APIClient().get(CURRENT, {"token": issued["token"]}).status_code == 401
    for key in ["ozs_x_y", "oza_x_y", "ozv_x_y", f"ozp_{PriceFeedToken.objects.get().prefix}_wrong"]:
        assert bearer(key).get(CURRENT).status_code == 401
    client = session(community.manager)
    key = sensitive(client, "/api/v1/auth/me/api-keys/", {"name": "Script"}).json()["key"]
    client.credentials(HTTP_AUTHORIZATION=f"Api-Key {key}")
    assert client.get(SERIES).status_code == 401
    assert client.post(TOKENS, {}, format="json").status_code == 401


def test_impersonation_cannot_issue(community):
    admin = factories.AdminFactory()
    jwt = make_jwt_for_user(community.manager, impersonator=(admin.pk, admin.session_version))
    response = bearer(jwt["access"]).post(TOKENS, {"name": "x", "zev": str(community.zev.pk)}, format="json")
    assert response.status_code == 403 and not PriceFeedToken.objects.exists()


@pytest.mark.parametrize("change", ["inactive", "pending", "disabled", "expired", "ended", "unlinked", "wrong_zev"])
def test_binding_revalidated_on_every_request(community, feed, change):
    assert feed.get(SERIES).status_code == 200
    if change == "inactive":
        type(community.alice_user).objects.filter(pk=community.alice_user.pk).update(is_active=False)
    elif change == "pending":
        type(community.alice_user).objects.filter(pk=community.alice_user.pk).update(must_change_password=True)
    elif change == "disabled":
        Zev.objects.filter(pk=community.zev.pk).update(disabled_at=timezone.now())
        assert not session(community.alice_user).get(ME).json()["can_create"]["price_feed"]
    elif change == "expired":
        PriceFeedToken.objects.update(expires_at=timezone.now())
    elif change == "wrong_zev":
        PriceFeedToken.objects.update(zev=factories.ZevFactory())
    else:
        updates = {"valid_to": date(2026, 1, 2)} if change == "ended" else {"user": None}
        Participant.objects.filter(pk=community.alice.pk).update(**updates)
    assert feed.get(SERIES).status_code == 401


def test_promotion_retires_token_even_if_participant_link_remains(community, feed):
    grant_manager(community.zev, community.alice_user)
    assert PriceFeedToken.objects.get().revoked_at is not None
    assert feed.get(SERIES).status_code == 401


def test_grant_loss_invalidates_unbound_token(community):
    secret = issue(community.manager, community.zev).json()["token"]
    assert bearer(secret).get(SERIES).status_code == 200
    ZevAccessGrant.objects.filter(user=community.manager).delete()
    assert bearer(secret).get(SERIES).status_code == 401


def test_participant_binding_never_falls_back_to_viewer_grant(community):
    user = community.alice_user
    ZevAccessGrant.objects.create(zev=community.zev, user=user, role=ZevAccessRole.VIEWER)
    user.refresh_from_db()
    bound = bearer(issue(user, community.zev, participant=str(community.alice.pk)).json()["token"])
    viewer = bearer(issue(user, community.zev).json()["token"])
    assert bound.get(SERIES).status_code == 200
    Participant.objects.filter(pk=community.alice.pk).update(user=None)
    assert bound.get(SERIES).status_code == 401
    assert viewer.get(SERIES).status_code == 200


def test_disabled_feature_blocks_issuance_and_reads_but_allows_revocation(community, feed):
    FeatureFlag.objects.filter(name=FeatureFlag.PRICE_FEED_ENABLED).update(enabled=False)
    assert issue(community.manager, community.zev).status_code == 404
    assert feed.get(SERIES).status_code == 401
    client = session(community.alice_user)
    assert not client.get(ME).json()["can_create"]["price_feed"]
    assert client.delete(f"{TOKENS}{PriceFeedToken.objects.get().pk}/").status_code == 204


@patch.object(PriceFeedThrottle, "THROTTLE_RATES", {"price_feed": "1/hour"})
def test_throttle_shared_by_routes_but_not_tokens(community, feed):
    assert feed.get(SERIES).status_code == 200
    assert feed.get(CURRENT).status_code == 429
    assert bearer(issue(community.manager, community.zev).json()["token"]).get(SERIES).status_code == 200


def test_prices_only_and_no_meter_queries(community, feed, django_assert_max_num_queries):
    tariff(community.zev, "0.24")
    tariff(community.zev, "0.06", category=TariffCategory.GRID_FEES)
    tariff(community.zev, component=None, billing_mode=BillingMode.MONTHLY_FEE, fixed_price_chf=Decimal("50"))
    tariff(factories.ZevFactory(), "0.88")
    with django_assert_max_num_queries(12) as queries:
        result = feed.get(SERIES)
    assert not any("meterreading" in q["sql"].lower() or "supplementaryreading" in q["sql"].lower() for q in queries)
    assert len(result.json()) == 192 and result[COMPLETE] == "true"
    assert result.json()[0] == {"start": "2026-06-10T12:00:00+02:00", "end": "2026-06-10T12:15:00+02:00", "price": 0.3}
    current = feed.get(CURRENT)
    assert "no-store" in current["Cache-Control"]
    assert current.json() == {
        "price": 0.3, "unit": "CHF/kWh", "component": "grid", "vat": "incl",
        "valid_from": "2026-06-10T12:00:00+02:00", "valid_until": "2026-06-10T12:15:00+02:00",
    }
    plain = feed.get(CURRENT, {"format": "plain"})
    assert plain["Content-Type"].startswith("text/plain") and Decimal(plain.content.decode()) == Decimal("0.3")
    assert feed.get(CURRENT, HTTP_ACCEPT="text/plain").content == plain.content


def test_format_negotiation_precedes_parameter_validation(feed):
    assert feed.get(CURRENT, {"format": "xml"}).status_code == 404
    assert feed.get(CURRENT, {"format": ["xml", "json"]}).status_code == 400
    assert feed.get(CURRENT, {"format": ["json", "xml"]}).status_code == 404
    assert feed.get(SERIES, {"format": "json"}).status_code == 200
    assert feed.get(SERIES, {"format": "plain"}).status_code == 404
    assert feed.get(SERIES, HTTP_ACCEPT="text/plain").status_code == 406


@pytest.mark.parametrize("params", [
    {"zev": "foreign"}, {"participant": "other"}, {"component": "blended"}, {"vat": "yes"},
    {"resolution": "5m"}, {"from": "2026-10-19", "to": "2026-10-26"},
    {"from": "2026-03-29T01:00:00"}, {"to": "abc"}, {"from": "2026-01-02", "to": "2026-01-02"},
    {"from": "2026-01-01", "to": "2026-01-09"}, {"from": "9999-12-31"}, {"vat": ["excl", "incl"]},
])
def test_refuses_scope_overrides_and_bad_queries(feed, params):
    assert feed.get(SERIES, params).status_code == 400


@pytest.mark.parametrize("start,end,count", [("2026-03-29", "2026-03-30", 92), ("2026-10-25", "2026-10-26", 100)])
def test_swiss_days(community, feed, start, end, count):
    row = tariff(community.zev)
    factories.TariffPeriodFactory(tariff=row, period_type="low", price_chf_per_kwh=Decimal("0.20"))
    # A Wednesday transition must not split Sunday's quarters.
    factories.TariffPeriodFactory(
        tariff=row, period_type="high", time_from="12:05", time_to="19:00", weekdays="2",
        price_chf_per_kwh=Decimal("0.30"),
    )
    rows = window(feed, start, end).json()
    assert len(rows) == count
    assert all(a["end"] == b["start"] for a, b in zip(rows, rows[1:]))
    repeated = [r["start"] for r in rows if "T02:00" in r["start"]]
    assert repeated == ([] if count == 92 else ["2026-10-25T02:00:00+02:00", "2026-10-25T02:00:00+01:00"])


def test_uses_each_version_and_exact_band_transition(community, feed):
    tariff(community.zev, "0.12", name="Grid", valid_to=date(2026, 6, 9))
    row = tariff(community.zev, name="Grid", valid_from=date(2026, 6, 10))
    factories.TariffPeriodFactory(tariff=row, period_type="low", price_chf_per_kwh=Decimal("0.18"))
    factories.TariffPeriodFactory(
        tariff=row, period_type="high", time_from="12:05", time_to="19:00", weekdays="2",
        price_chf_per_kwh=Decimal("0.30"),
    )
    rows = window(feed, "2026-06-09T21:55:00Z", "2026-06-09T22:15:00Z").json()
    assert rows[0]["start"] == "2026-06-09T23:55:00+02:00"
    assert [row["price"] for row in rows] == [0.12, 0.18]
    current = feed.get(CURRENT).json()
    assert current["valid_from"] == "2026-06-10T12:05:00+02:00" and current["price"] == 0.30
    start, end = "2026-06-10T10:00:00Z", "2026-06-10T10:30:00Z"
    exact = window(feed, start, end)
    assert exact[COMPLETE] == "true"
    assert [r["price"] for r in exact.json()] == [0.18, 0.30, 0.30]
    quarters = window(feed, start, end, resolution="15m")
    assert quarters[COMPLETE] == "false" and quarters.json() == exact.json()[2:]
    clipped = window(feed, "2026-06-10T10:05:00Z", "2026-06-10T10:29:00Z", resolution="15m")
    assert clipped[COMPLETE] == "false" and clipped.json() == []


@pytest.mark.parametrize("mode", [VatMode.REGISTERED, VatMode.INCLUSIVE, VatMode.NOT_REGISTERED])
def test_vat_and_percentage_use_the_whole_grid_base_once(community, feed, mode):
    clear_vat_rates()
    VatRate.objects.create(valid_from=date(2026, 1, 1), rate=Decimal("0.081"))
    Zev.objects.filter(pk=community.zev.pk).update(vat_mode=mode)
    tariff(community.zev, "0.2")
    tariff(community.zev, "0.1", category=TariffCategory.LEVIES)
    row = tariff(community.zev, component="local", billing_mode=BillingMode.PERCENTAGE_OF_ENERGY)
    factories.TariffPeriodFactory(tariff=row, price_chf_per_kwh=None, percentage=Decimal("80"))
    assert feed.get(CURRENT, {"component": "local", "vat": "excl"}).json()["price"] == 0.24
    gross = 0.24 if mode == VatMode.NOT_REGISTERED else 0.25944
    assert feed.get(CURRENT, {"component": "local"}).json()["price"] == gross
    community.zev.refresh_from_db()
    progression = build_progression(
        community.zev, Tariff.objects.filter(zev=community.zev).prefetch_related("periods"), "local",
        date_from=NOW.date(), date_to=NOW.date(), today=NOW.date(),
    )
    slot = progression["intervals"][0]["slots"][0]
    assert float(slot["gross"] or slot["net"]) == gross
    tariff(community.zev, "-0.02", component="feed_in")
    assert feed.get(CURRENT, {"component": "feed_in"}).json()["price"] == -0.02


def test_unpublished_or_partial_dynamic_slots_never_become_zero_or_just_the_static_fee(community, feed):
    source = make_source(url="https://example.invalid/grid", tariff_type="electricity")
    tariff(community.zev, dynamic_source=source)
    tariff(community.zev, "0.01", category="grid_fees")
    row = tariff(community.zev, component="local", billing_mode=BillingMode.PERCENTAGE_OF_ENERGY)
    factories.TariffPeriodFactory(tariff=row, price_chf_per_kwh=None, percentage=Decimal("50"))
    start = NOW.replace(minute=0)
    point(source, start, start + timedelta(minutes=8), "0.2")
    point(source, start + timedelta(minutes=15), start + timedelta(minutes=30), "-0.05")
    point(source, start + timedelta(minutes=45), start + timedelta(hours=1), "-0.01")
    assert feed.get(CURRENT).status_code == 404
    plain = feed.get(CURRENT, {"format": "plain"})
    assert plain.status_code == 404 and plain.content == b""
    for component, prices in [("grid", [-0.04, 0]), ("local", [-0.02, 0])]:
        response = feed.get(SERIES, {"component": component})
        assert response[COMPLETE] == "false"
        assert [r["price"] for r in response.json()] == prices
    tariff(community.zev, "0.09", component="feed_in")
    assert feed.get(CURRENT, {"component": "feed_in"}).json()["price"] == 0.09


def test_overlap_invalidates_only_the_affected_quarter_even_for_clipped_windows(community, feed):
    source = make_source(url="https://example.invalid/grid", tariff_type="electricity")
    tariff(community.zev, dynamic_source=source)
    start = NOW.replace(minute=0)
    point(source, start, start + timedelta(minutes=45), "0.23")
    point(source, start + timedelta(minutes=16), start + timedelta(minutes=19), "0.33")
    assert feed.get(CURRENT).json()["price"] == 0.23
    series = feed.get(SERIES)
    assert series[COMPLETE] == "false"
    assert [(r["start"][11:16], r["price"]) for r in series.json()] == [("12:00", 0.23), ("12:30", 0.23)]
    for left, right in [(15, 16), (20, 30)]:
        clipped = window(feed, start.replace(minute=left).isoformat(), start.replace(minute=right).isoformat())
        assert clipped[COMPLETE] == "false" and clipped.json() == []
    with patch("tariffs.price_feed.views.timezone.now", return_value=start.replace(minute=20)):
        assert feed.get(CURRENT).status_code == 404


def test_missing_bands_and_missing_grid_base(community, feed):
    row = tariff(community.zev, component="local", billing_mode=BillingMode.PERCENTAGE_OF_ENERGY)
    factories.TariffPeriodFactory(tariff=row, price_chf_per_kwh=None, percentage=Decimal("50"))
    assert feed.get(CURRENT, {"component": "local"}).status_code == 404
    tariff(community.zev)
    for component in EnergyType.values:
        response = feed.get(SERIES, {"component": component})
        assert response.json() == [] and response[COMPLETE] == "false"
    row.periods.update(percentage=Decimal("0"))
    assert feed.get(CURRENT, {"component": "local"}).json()["price"] == 0


@pytest.mark.parametrize("premium", [False, True])
def test_bfe_floor_and_premium_wait_for_publication(community, feed, premium):
    market, reference = make_premium_sources()
    feed_in_tariff(market, reference, zev=community.zev, premium=premium)
    start = period_start_dt(date(2027, 1, 1))
    point(market, start, start + timedelta(minutes=15), "-0.05")

    def prices():
        return window(feed, "2027-01-01", "2027-01-01T00:15:00+01:00", component="feed_in").json()

    assert prices() == []
    point(reference, start, period_start_dt(date(2027, 4, 1)), "0.04")
    assert [r["price"] for r in prices()] == ([-0.03] if premium else [0.06])


@pytest.mark.parametrize("options", [{}, {"resolution": "15m"}])
def test_supply_demand_omits_only_the_measured_window(community, feed, options):
    zev = community.zev
    tariff(zev, ".21")
    tariff(zev, ".09", component="feed_in")
    tariff(zev, ".17", component="local", valid_to=date(2026, 6, 9))
    tariff(zev, component="local", valid_from=date(2026, 6, 10), billing_mode=BillingMode.SUPPLY_DEMAND)
    tariff(zev, ".01", component="local", category=TariffCategory.LEVIES)
    result = feed.get(CURRENT, {"component": "local"})
    assert result.status_code == 404 and result.json()["complete"] is False
    plain = feed.get(CURRENT, {"component": "local", "format": "plain"})
    assert plain.status_code == 404 and plain.content == b""
    assert feed.get(CURRENT).json()["price"] == .21
    assert feed.get(CURRENT, {"component": "feed_in"}).json()["price"] == .09
    series = window(feed, "2026-06-09T21:45:00Z", "2026-06-09T22:15:00Z", component="local", **options)
    assert series[COMPLETE] == "false"
    assert [entry["price"] for entry in series.json()] == [.18]
