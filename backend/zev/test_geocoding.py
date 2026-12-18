"""Tests for the Nominatim-backed building geocoding + cache layer."""
import json
import logging
import urllib.error
from unittest import mock

import pytest
from django.core.cache import cache
from django.db import transaction

from accounts.models import FeatureFlag
from config.logging import Event, SafeFormatter
from zev import geocoding
from zev.models import Building
from zev.tasks import trigger_building_geocode_if_address_present, warm_building_geocode_cache_task
from testing import factories

pytestmark = pytest.mark.django_db


def make_building(**fields):
    return Building.objects.create(zev=factories.ZevFactory(), name="Haus", **fields)


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def geocoding_enabled():
    # Off by default (#796) — this module is specifically about the geocoding
    # subsystem's behavior, so turn it on here and let
    # TestGeocodingFeatureFlag below cover the off state.
    FeatureFlag.objects.update_or_create(
        name=FeatureFlag.PARTICIPANT_GEOCODING_ENABLED, defaults={"enabled": True}
    )
    yield


_A_POLYGON = {
    "type": "Polygon",
    "coordinates": [[[8.54, 47.36], [8.541, 47.36], [8.5405, 47.3605], [8.54, 47.36]]],
}
_ADDRESS = {"address_line1": "Private Lane 17", "postal_code": "ZIP-1234", "city": "Testdorf"}
_ERROR_TEXT = f"private-provider-detail {geocoding.NOMINATIM_SEARCH_URL}?street=Private+Lane+17&city=Testdorf"


def _assert_no_private_details(text):
    for detail in (*_ADDRESS.values(), "Private+Lane+17", geocoding.NOMINATIM_SEARCH_URL, "private-provider-detail"):
        assert detail not in text


def _assert_safe_warning(caplog, event, error_class):
    record, = (r for r in caplog.records if r.name == geocoding.__name__)
    assert record.levelno == logging.WARNING
    assert record.msg is event
    assert record.exception_class is error_class
    assert record.exc_info is None
    assert not record.args
    line = SafeFormatter("json").format(record)
    assert json.loads(line)["error"] == {"type": error_class.__name__}
    _assert_no_private_details(line)
    _assert_no_private_details(caplog.text)


def _nominatim_response(*, boundingbox, addresstype="building", geojson=_A_POLYGON):
    return [
        {
            "boundingbox": boundingbox,
            "addresstype": addresstype,
            "geojson": geojson,
        }
    ]


class FakeHttpResponse:
    def __init__(self, payload):
        self._payload = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestGeocodeBuildingFootprint:
    def test_returns_none_when_address_line1_or_city_is_blank(self):
        assert geocoding.geocode_building_footprint("", "8000", "Zurich") is None
        assert geocoding.geocode_building_footprint("Main Street 1", "8000", "") is None

    def test_parses_a_building_scale_match_into_its_real_polygon(self):
        payload = _nominatim_response(boundingbox=["47.36", "47.37", "8.54", "8.55"])
        with mock.patch("urllib.request.urlopen", return_value=FakeHttpResponse(payload)):
            footprint = geocoding.geocode_building_footprint("Main Street 1", "8000", "Zurich")

        # The actual angled polygon, not a derived axis-aligned rectangle.
        assert footprint == _A_POLYGON

    def test_rejects_a_coarse_match_by_address_type_and_size(self):
        # A whole postal-code-area fallback match: not tagged as a building,
        # and its bounding box spans far more than a single building.
        payload = _nominatim_response(
            boundingbox=["47.30", "47.45", "8.40", "8.60"],
            addresstype="postcode",
        )
        with mock.patch("urllib.request.urlopen", return_value=FakeHttpResponse(payload)):
            assert geocoding.geocode_building_footprint("Main Street 1", "8000", "Zurich") is None

    def test_accepts_a_small_bbox_even_without_a_building_addresstype(self):
        # Small enough to plausibly be a single building regardless of tagging.
        payload = _nominatim_response(boundingbox=["47.3700", "47.3705", "8.5400", "8.5405"], addresstype="residential")
        with mock.patch("urllib.request.urlopen", return_value=FakeHttpResponse(payload)):
            assert geocoding.geocode_building_footprint("Main Street 1", "8000", "Zurich") is not None

    def test_rejects_a_match_with_no_mapped_polygon(self):
        # Nominatim resolved an address point but there's no drawn building
        # footprint in OSM for it (e.g. a bare housenumber node) — geojson is
        # a Point, not a Polygon/MultiPolygon.
        payload = _nominatim_response(
            boundingbox=["47.3700", "47.3705", "8.5400", "8.5405"],
            geojson={"type": "Point", "coordinates": [8.54, 47.37]},
        )
        with mock.patch("urllib.request.urlopen", return_value=FakeHttpResponse(payload)):
            assert geocoding.geocode_building_footprint("Main Street 1", "8000", "Zurich") is None

    def test_returns_none_when_no_results(self):
        with mock.patch("urllib.request.urlopen", return_value=FakeHttpResponse([])):
            assert geocoding.geocode_building_footprint("Nowhere Street", "0000", "Nowhere") is None

    @pytest.mark.parametrize("error", [
        urllib.error.URLError(_ERROR_TEXT),
        TimeoutError(_ERROR_TEXT),
        json.JSONDecodeError(_ERROR_TEXT, "", 0),
    ])
    def test_failed_lookup_logs_only_the_error_class_and_returns_none(self, error, caplog):
        with mock.patch("urllib.request.urlopen", side_effect=error):
            assert geocoding.geocode_building_footprint(**_ADDRESS) is None
        _assert_safe_warning(caplog, Event.LOOKUP_FAILED, type(error))

    def test_malformed_response_does_not_log_the_invalid_value(self, caplog):
        # float() quotes the rejected value in its ValueError.
        payload = _nominatim_response(boundingbox=[_ERROR_TEXT, "47.37", "8.54", "8.55"], addresstype="residential")
        with mock.patch("urllib.request.urlopen", return_value=FakeHttpResponse(payload)):
            assert geocoding.geocode_building_footprint(**_ADDRESS) is None
        _assert_safe_warning(caplog, Event.LOOKUP_INVALID, ValueError)


class TestWarmGeocodeCache:
    def test_positive_result_is_cached_and_readable(self):
        with mock.patch("zev.geocoding.geocode_building_footprint", return_value=_A_POLYGON) as geocode:
            geocoding.warm_geocode_cache("Main Street 1", "8000", "Zurich")

        geocode.assert_called_once_with("Main Street 1", "8000", "Zurich")
        assert geocoding.get_cached_building_footprint("Main Street 1", "8000", "Zurich") == _A_POLYGON

    def test_negative_result_is_cached_as_not_found(self):
        with mock.patch("zev.geocoding.geocode_building_footprint", return_value=None):
            geocoding.warm_geocode_cache("Nowhere Street", "0000", "Nowhere")

        assert geocoding.get_cached_building_footprint("Nowhere Street", "0000", "Nowhere") is None

    def test_a_cached_address_is_never_looked_up_twice(self):
        # Same building, two different participants — Nominatim should only
        # ever be called once for the shared address.
        with mock.patch("zev.geocoding.geocode_building_footprint", return_value=_A_POLYGON) as geocode:
            geocoding.warm_geocode_cache("Main Street 1", "8000", "Zurich")
            geocoding.warm_geocode_cache("Main Street 1", "8000", "Zurich")

        geocode.assert_called_once()

    def test_a_cached_negative_result_is_not_retried_immediately(self):
        with mock.patch("zev.geocoding.geocode_building_footprint", return_value=None) as geocode:
            geocoding.warm_geocode_cache("Nowhere Street", "0000", "Nowhere")
            geocoding.warm_geocode_cache("Nowhere Street", "0000", "Nowhere")

        geocode.assert_called_once()

    def test_get_cached_building_footprint_is_none_when_never_warmed(self):
        assert geocoding.get_cached_building_footprint("Untouched Street 1", "8000", "Zurich") is None

    def test_get_cached_building_footprint_is_none_for_blank_address(self):
        assert geocoding.get_cached_building_footprint("", "8000", "Zurich") is None

    def test_cache_read_failure_logs_no_address_or_traceback(self, caplog):
        with mock.patch("zev.geocoding.cache") as backend, mock.patch("urllib.request.urlopen") as lookup:
            backend.get.side_effect = ConnectionError(_ERROR_TEXT)
            assert geocoding.get_cached_building_footprint(**_ADDRESS) is None
        lookup.assert_not_called()
        _assert_safe_warning(caplog, Event.CACHE_FAILED, ConnectionError)


class TestWarmBuildingGeocodeCacheTask:
    def test_missing_building_returns_without_error(self):
        warm_building_geocode_cache_task.run("00000000-0000-0000-0000-000000000000")

    def test_building_without_address_is_skipped(self):
        building = make_building()
        with mock.patch("zev.geocoding.warm_geocode_cache") as warm:
            warm_building_geocode_cache_task.run(str(building.pk))
        warm.assert_not_called()

    def test_building_with_address_triggers_cache_warm(self):
        building = make_building(
            address_line1="Main Street 1", postal_code="8000", city="Zurich",
        )
        with mock.patch("zev.geocoding.warm_geocode_cache", return_value=_A_POLYGON) as warm:
            assert warm_building_geocode_cache_task.run(str(building.pk)) is None
        warm.assert_called_once_with("Main Street 1", "8000", "Zurich")

    def test_failed_lookup_is_cached_as_a_negative_result(self, caplog):
        building = make_building(**_ADDRESS)
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError(_ERROR_TEXT)) as lookup:
            warm_building_geocode_cache_task.run(str(building.pk))
            warm_building_geocode_cache_task.run(str(building.pk))
        lookup.assert_called_once()
        _assert_safe_warning(caplog, Event.LOOKUP_FAILED, urllib.error.URLError)

    @pytest.mark.parametrize("operation", ["get", "set"])
    def test_celery_reports_failed_warmup_without_private_details(self, operation, caplog):
        building = make_building(**_ADDRESS)
        with (
            mock.patch("zev.geocoding.cache") as backend,
            mock.patch("urllib.request.urlopen", return_value=FakeHttpResponse([])) as lookup,
            caplog.at_level(logging.INFO, logger="celery.app.trace"),
        ):
            backend.get.return_value = None
            getattr(backend, operation).side_effect = ConnectionError(_ERROR_TEXT)
            result = warm_building_geocode_cache_task.apply(args=(str(building.pk),), throw=False)

        assert result.failed()
        assert lookup.call_count == (0 if operation == "get" else 1)
        assert "Geocoding cache warm-up failed (ConnectionError)" in caplog.text
        assert "Traceback" not in caplog.text
        _assert_no_private_details(caplog.text)
        _assert_no_private_details(result.traceback or "")


class TestTriggerBuildingGeocodeIfAddressPresent:
    def test_enqueues_when_address_present(self, django_capture_on_commit_callbacks):
        building = make_building(
            address_line1="Main Street 1", postal_code="8000", city="Zurich",
        )
        with (
            mock.patch("zev.tasks.warm_building_geocode_cache_task.delay") as delay,
            django_capture_on_commit_callbacks(execute=True),
        ):
            trigger_building_geocode_if_address_present(building)
        delay.assert_called_once_with(str(building.pk))

    def test_enqueues_only_after_transaction_commits(self, django_capture_on_commit_callbacks):
        building = make_building(
            address_line1="Main Street 1", postal_code="8000", city="Zurich",
        )
        with (
            mock.patch("zev.tasks.warm_building_geocode_cache_task.delay") as delay,
            django_capture_on_commit_callbacks(execute=True),
        ):
            with transaction.atomic():
                trigger_building_geocode_if_address_present(building)
                delay.assert_not_called()
            delay.assert_not_called()
        delay.assert_called_once_with(str(building.pk))

    def test_does_not_enqueue_without_an_address(self, django_capture_on_commit_callbacks):
        building = make_building()
        with (
            mock.patch("zev.tasks.warm_building_geocode_cache_task.delay") as delay,
            django_capture_on_commit_callbacks(execute=True),
        ):
            trigger_building_geocode_if_address_present(building)
        delay.assert_not_called()


class TestGeocodingFeatureFlag:
    """``FeatureFlag.PARTICIPANT_GEOCODING_ENABLED`` is off by default (#796):
    no automatic lookup should reach Nominatim, and no cache warm-up
    should be enqueued, until an admin turns it on.
    """

    @pytest.fixture(autouse=True)
    def geocoding_disabled(self):
        FeatureFlag.objects.update_or_create(
            name=FeatureFlag.PARTICIPANT_GEOCODING_ENABLED, defaults={"enabled": False}
        )
        yield

    def test_flag_defaults_to_off(self):
        FeatureFlag.objects.filter(name=FeatureFlag.PARTICIPANT_GEOCODING_ENABLED).delete()
        assert FeatureFlag.is_enabled(FeatureFlag.PARTICIPANT_GEOCODING_ENABLED) is False

    def test_warm_geocode_cache_is_a_noop_and_never_calls_nominatim(self):
        with mock.patch("zev.geocoding.geocode_building_footprint") as geocode:
            geocoding.warm_geocode_cache("Main Street 1", "8000", "Zurich")

        geocode.assert_not_called()
        assert geocoding.get_cached_building_footprint("Main Street 1", "8000", "Zurich") is None

    def test_does_not_enqueue_even_with_an_address(self, django_capture_on_commit_callbacks):
        building = make_building(
            address_line1="Main Street 1", postal_code="8000", city="Zurich",
        )
        with (
            mock.patch("zev.tasks.warm_building_geocode_cache_task.delay") as delay,
            django_capture_on_commit_callbacks(execute=True),
        ):
            trigger_building_geocode_if_address_present(building)
        delay.assert_not_called()

    def test_enabling_the_flag_unblocks_new_lookups(self):
        with mock.patch("zev.geocoding.geocode_building_footprint", return_value=_A_POLYGON) as geocode:
            geocoding.warm_geocode_cache("Main Street 1", "8000", "Zurich")
        geocode.assert_not_called()

        FeatureFlag.objects.filter(name=FeatureFlag.PARTICIPANT_GEOCODING_ENABLED).update(enabled=True)

        with mock.patch("zev.geocoding.geocode_building_footprint", return_value=_A_POLYGON) as geocode:
            geocoding.warm_geocode_cache("Main Street 1", "8000", "Zurich")
        geocode.assert_called_once_with("Main Street 1", "8000", "Zurich")
