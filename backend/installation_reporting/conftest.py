"""A configured installation, a scripted collector and a movable clock."""

from datetime import timedelta

import pytest
from django.utils import timezone

from . import configuration, delivery, service, transport

ORIGIN = "https://collector.example.test"
INVITATION = "EXAMPLE-invitation-not-issued-00"
DISCLOSED = {
    "ORIGIN": ORIGIN,
    "OPERATOR_NAME": "Example operator",
    "HOSTING_REGION": "Example region",
    "PRIVACY_CONTACT": "privacy@example.test",
}
BASE = "/api/v1/installation-reporting/"
CONFIRM = {"policy_version": configuration.POLICY_VERSION, "destination": ORIGIN}

REGISTERED = transport.Result(status=201, code="registered")
ACCEPTED = transport.Result(status=201, code="accepted")
DELETED = transport.Result(status=204)
UNAVAILABLE = transport.Result(status=503, code="unavailable")


@pytest.fixture
def configured(settings):
    """Opt out of the suite-wide hard-off. Nothing reaches a socket: see ``collector``."""
    settings.INSTALLATION_REPORTING_HARD_OFF = False
    settings.INSTALLATION_REPORTING = dict(DISCLOSED)
    return settings


class Collector:
    """Stands in for ``transport.send`` and records every request."""

    def __init__(self):
        self.calls = []
        self.answers = []

    def answer(self, *results):
        self.answers.extend(results)

    def __call__(self, method, url, credential, body=None):
        self.calls.append((method, url, credential, body))
        assert self.answers, f"unexpected request: {method} {url}"
        result = self.answers.pop(0)
        return result() if callable(result) else result


@pytest.fixture
def collector(monkeypatch):
    fake = Collector()
    monkeypatch.setattr(delivery.transport, "send", fake)
    return fake


class Clock:
    def __init__(self):
        self.offset = timedelta()

    def now(self):
        return timezone.now() + self.offset

    def advance(self, **delta):
        self.offset += timedelta(**delta)


@pytest.fixture
def clock(monkeypatch):
    fake = Clock()
    monkeypatch.setattr(service, "now", fake.now)
    monkeypatch.setattr(delivery, "now", fake.now)
    return fake
