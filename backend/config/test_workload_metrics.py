"""Exercise instrumentation and merge mmap files from separate interpreters."""

import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from prometheus_client.parser import text_string_to_metric_families

from config import workload_metrics
from config.logging import SafeFormatter

CANARY = "sensitive-tenant-123"


def test_disabled_and_unwritable_metrics_do_not_affect_requests(monkeypatch, tmp_path, caplog):
    from audit.middleware import AuditRequestContextMiddleware
    from django.http import HttpResponse
    from django.test import RequestFactory

    handle = AuditRequestContextMiddleware(lambda request: HttpResponse(status=204))
    request = RequestFactory().get("/" + CANARY)
    with patch.object(workload_metrics, "_requests", side_effect=OSError(CANARY)) as instrument:
        monkeypatch.delenv("PROMETHEUS_MULTIPROC_DIR", raising=False)
        assert handle(request).status_code == 204
        instrument.assert_not_called()
        monkeypatch.setenv("PROMETHEUS_MULTIPROC_DIR", str(tmp_path))
        (tmp_path / ".active").touch()
        # The logging smoke task drives this middleware without an HTTP response.
        AuditRequestContextMiddleware(lambda req: object())(request)
        instrument.assert_not_called()
        assert handle(request).status_code == 204
        assert handle(request).status_code == 204
        instrument.assert_called_once()
        assert not (tmp_path / ".active").exists()

    assert any("Could not record workload metric" in row.getMessage() for row in caplog.records)
    assert all(CANARY not in SafeFormatter("json").format(row) for row in caplog.records)


def test_low_space_disables_recording_once(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("PROMETHEUS_MULTIPROC_DIR", str(tmp_path))
    (tmp_path / ".active").touch()
    with patch("os.fstatvfs", return_value=SimpleNamespace(f_bavail=1, f_frsize=4096)), patch.object(
        workload_metrics, "_last_tick"
    ) as instrument:
        workload_metrics.record_tick()
        workload_metrics.record_tick()
        instrument.assert_not_called()
    assert not (tmp_path / ".active").exists()
    assert sum("Could not record workload metric" in r.getMessage() for r in caplog.records) == 1


def test_only_configured_scopes_and_registered_tasks_are_counted(tmp_path, monkeypatch):
    monkeypatch.setenv("PROMETHEUS_MULTIPROC_DIR", str(tmp_path))
    with patch.object(workload_metrics, "_series") as series:
        workload_metrics.record_rejection(CANARY)
        workload_metrics.record_attempt(SimpleNamespace(name=CANARY, app=SimpleNamespace(tasks={})), "SUCCESS")
        series.assert_not_called()


def test_reader_logging_respects_debug_and_explicit_format(monkeypatch, capsys):
    import json
    from metrics_http import _reader_event

    monkeypatch.setenv("DEBUG", "True")
    monkeypatch.delenv("LOG_FORMAT", raising=False)
    monkeypatch.setenv("LOG_LEVEL", "INFO")
    _reader_event(True)
    assert "INFO metrics_http Metrics server ready" in capsys.readouterr().err
    monkeypatch.setenv("LOG_FORMAT", "json")
    _reader_event(False)
    assert json.loads(capsys.readouterr().err)["event"]["action"] == "metrics-failed"


def _write_samples():
    import django

    django.setup()
    from django.http import HttpResponse
    from django.test import RequestFactory
    from django.urls import resolve
    from django_celery_beat.schedulers import DatabaseScheduler

    from accounts.throttling import AuthLoginThrottle
    from audit.middleware import AuditRequestContextMiddleware
    from config.celery import app
    from config.scheduler import MonitoredDatabaseScheduler

    factory = RequestFactory()
    path = "/api/v1/auth/token/"
    request = factory.post(path + "?secret=" + CANARY, HTTP_X_REQUEST_ID=CANARY)
    request.resolver_match = resolve(path)
    throttle = AuthLoginThrottle()
    throttle.rate = "1/minute"
    throttle.num_requests, throttle.duration = throttle.parse_rate(throttle.rate)

    def respond(request):
        return HttpResponse(status=200 if throttle.allow_request(request, None) else 429)

    handle = AuditRequestContextMiddleware(respond)
    assert handle(request).status_code == 200
    assert handle(request).status_code == 429
    unknown = factory.generic(CANARY, "/" + CANARY)
    AuditRequestContextMiddleware(lambda req: HttpResponse(status=404))(unknown)

    @app.task(bind=True, name="test.sample")
    def sample(self, secret):
        if not self.request.retries:
            raise self.retry(countdown=0)
        return 1

    @app.task(name="test.failure")
    def failure():
        raise ValueError(CANARY)

    assert sample.apply(args=[CANARY], throw=False).successful()
    assert failure.apply(throw=False).failed()
    with patch.object(DatabaseScheduler, "tick", return_value=3):
        assert MonitoredDatabaseScheduler.__new__(MonitoredDatabaseScheduler).tick() == 3


@pytest.fixture(scope="module")
def workload_output(tmp_path_factory):
    import fcntl
    from metrics_http import _workloads, MetricsError

    tmp_path = tmp_path_factory.mktemp("workload")
    with pytest.MonkeyPatch.context() as monkeypatch, (tmp_path / ".active").open("w") as active:
        fcntl.flock(active, fcntl.LOCK_EX)
        monkeypatch.setenv("PROMETHEUS_MULTIPROC_DIR", str(tmp_path))
        _run_writers()
        output = _workloads().decode()
        assert _workloads().decode() == output
        fcntl.flock(active, fcntl.LOCK_UN)
        with pytest.raises(MetricsError):
            _workloads()
    return output


def _run_writers():
    # The client chooses storage when it is imported. Each interpreter writes
    # its own files and exits before the reader runs.
    for _ in range(2):
        subprocess.run(
            [sys.executable, "-m", "config.test_workload_metrics"],
            cwd=Path(__file__).resolve().parents[1],
            env={**os.environ, "DJANGO_SETTINGS_MODULE": "config.settings_test", "DEBUG": "True"},
            check=True, timeout=45,
        )


def test_workload_privacy(workload_output):
    assert CANARY.lower() not in workload_output.lower()
    for family in text_string_to_metric_families(workload_output):
        assert family.name != "openzev_metrics_collection_success"
        for sample in family.samples:
            assert "pid" not in sample.labels
            assert all("/api/" not in value for value in sample.labels.values())


def test_multiprocess_aggregation(workload_output):
    samples = [s for family in text_string_to_metric_families(workload_output) for s in family.samples]

    def value(name, **labels):
        sample, = [s for s in samples if s.name == "openzev_" + name and s.labels == labels]
        return sample.value

    for status in ("200", "429"):
        http = dict(method="POST", view="token_obtain_pair", status=status)
        assert value("http_request_duration_seconds_count", **http) == 2
        assert value("http_request_duration_seconds_bucket", **http, le="+Inf") == 2
        assert value("http_request_duration_seconds_sum", **http) >= 0
    assert value("http_request_duration_seconds_count", method="OTHER", status="404", view="unresolved") == 2
    assert value("throttle_rejections_total", scope="auth_login") == 2
    assert value("celery_task_attempts_total", task="test.sample", outcome="success") == 2
    assert value("celery_task_attempts_total", task="test.sample", outcome="retry") == 2
    assert value("celery_task_attempts_total", task="test.failure", outcome="failure") == 2
    assert value("celery_beat_last_tick_timestamp_seconds") > 0
    assert sum(s.value for s in samples if s.name == "openzev_celery_task_attempts_total") == 6


if __name__ == "__main__":
    _write_samples()
