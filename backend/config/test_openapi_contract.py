import pytest
from django.core.exceptions import ImproperlyConfigured

from config.openapi_contract import TARIFF_ROUTES, tariff_patterns, tariffs, urlpatterns
from testing.openapi import snapshot_validator


def test_tariff_contract_selects_only_the_named_routes():
    resolver = next(group for group in urlpatterns if group.pattern == tariffs.pattern)
    assert {route.name for route in resolver.url_patterns} == TARIFF_ROUTES


def test_missing_tariff_routes_are_reported_together():
    removed = {"tariff-detail", "vse-tariff-import-apply"}
    routes = [route for route in tariffs.url_patterns if route.name not in removed]
    with pytest.raises(ImproperlyConfigured, match="tariff-detail, vse-tariff-import-apply"):
        tariff_patterns(routes)


@pytest.mark.parametrize("format_name", ["date-time", "uri"])
def test_snapshot_validation_checks_formats(format_name):
    # jsonschema silently accepts unknown formats when the optional validators are missing.
    validator = snapshot_validator({"type": "string", "format": format_name})
    assert not validator.is_valid("invalid value")
