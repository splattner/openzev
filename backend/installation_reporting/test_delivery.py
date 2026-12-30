"""Claims, retries, result handling and the transport itself."""

import ipaddress
import json
import logging
import ssl
import threading
from datetime import UTC, datetime, timedelta
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from django.db import connection

from config import net

from . import delivery, tasks, transport
from .conftest import ACCEPTED, BASE, UNAVAILABLE
from .helpers import act, enable, report_once, row

pytestmark = pytest.mark.django_db


def in_thread(function, errors):
    def run():
        try:
            function()
        except BaseException as exc:  # noqa: BLE001 - reported by the test
            errors.append(exc)
        finally:
            connection.close()

    thread = threading.Thread(target=run)
    thread.start()
    return thread


@pytest.mark.django_db(transaction=True)
def test_concurrent_workers_send_once(configured, collector, admin_client):
    if not connection.features.has_select_for_update:
        pytest.skip("Needs row locks (PostgreSQL).")
    enable(admin_client, collector)
    sending, release, errors = threading.Event(), threading.Event(), []

    def slow():
        sending.set()
        assert release.wait(10)
        return ACCEPTED

    collector.answer(slow)
    first = in_thread(delivery.tick, errors)
    assert sending.wait(10)
    others = [in_thread(delivery.tick, errors) for _ in range(4)]
    for thread in others:
        thread.join(10)
    release.set()
    first.join(10)
    assert not errors
    assert len(collector.calls) == 2  # Registration and exactly one report.
    assert row().last_sent_report and row().lease_token is None


def test_stale_lease_and_generation_are_ignored(configured, collector, clock, admin_client):
    enable(admin_client, collector)
    first = delivery._claim()
    assert delivery._claim() is None  # Live lease.
    clock.advance(minutes=6)
    second = delivery._claim()
    assert second.token != first.token
    assert delivery._prepare(first) is None
    delivery._apply(first, ACCEPTED)
    assert row().last_success_at is None and row().lease_token == second.token

    act(admin_client, "disable")
    assert delivery._prepare(second) is None
    delivery._apply(second, ACCEPTED)
    assert row().state == "stopped" and row().last_success_at is None
    assert len(collector.calls) == 1


def test_retry_resends_identical_body_and_expires(configured, collector, clock, admin_client):
    enable(admin_client, collector)
    report_once(collector, UNAVAILABLE)
    first_body = collector.calls[-1][3]
    assert timedelta(minutes=11) < row().next_attempt_at - clock.now() < timedelta(minutes=19)
    delivery.tick()
    assert len(collector.calls) == 2  # Not due.
    clock.advance(minutes=19)
    report_once(collector, transport.Result(status=429, code="rate_limited", retry_after=7200))
    assert collector.calls[-1][3] == first_body
    assert timedelta(minutes=119) < row().next_attempt_at - clock.now() <= timedelta(hours=2)
    clock.advance(hours=24)
    report_once(collector)
    fresh = json.loads(collector.calls[-1][3])
    assert fresh["report_id"] != json.loads(first_body)["report_id"]
    assert row().last_sent_report == fresh and row().pending_report is None and row().attempt_count == 0
    assert timedelta(hours=23) < row().next_attempt_at - clock.now() <= timedelta(hours=24, minutes=30)

    # After the third retry the report is dropped and the next one sampled a day later.
    clock.advance(hours=25)
    for _ in range(4):
        report_once(collector, UNAVAILABLE)
        delay = row().next_attempt_at - clock.now()
        clock.offset += delay
    assert row().pending_report is None and delay == pytest.approx(timedelta(hours=24), abs=timedelta(seconds=2))


@pytest.mark.parametrize("result", [
    transport.Result(status=401), transport.Result(status=403), transport.Result(status=403, code="blocked"),
    transport.Result(status=200), transport.Result(status=201, code="registered"),
    transport.Result(status=204), transport.Result(status=404, code="invalid_credential"),
    transport.Result(status=502), transport.Result(error="tls"), transport.Result(error="redirect"),
])
def test_intermediary_responses_are_transient(configured, collector, clock, admin_client, result):
    enable(admin_client, collector)
    report_once(collector, result)
    state = row()
    assert state.state == "active" and state.pending_report and state.last_success_at is None
    assert state.last_error in {"unexpected_response", "server_error", "tls", "redirect"}
    assert state.attempt_count == 1


def test_outage_does_not_raise(configured, collector, admin_client, caplog):
    with caplog.at_level(logging.DEBUG):
        status = enable(admin_client, collector, transport.Result(error="network"))
        collector.answer(transport.Result(error="timeout"))
        row_before = row()
        type(row_before).objects.update(next_attempt_at=row_before.consented_at)
        tasks.run_installation_reporting()
    assert status["state"] == "registering"
    assert admin_client.get(BASE).json()["last_error"] == "timeout"
    assert [record.__dict__["error_code"] for record in caplog.records
            if record.name == "installation_reporting.delivery"] == ["network", "timeout"]
    for _, _, credential, body in collector.calls:
        assert credential not in caplog.text and json.loads(body)["invitation"] not in caplog.text


def _certificate(tmp_path):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    moment = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(1).not_valid_before(moment - timedelta(days=1)).not_valid_after(moment + timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName(
            [x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    pem = tmp_path / "server.pem"
    pem.write_bytes(
        key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        + certificate.public_bytes(serialization.Encoding.PEM)
    )
    return pem


class _Handler(BaseHTTPRequestHandler):
    seen = []
    answers = {
        "/ok": (201, {}, b'{"code":"accepted"}'),
        "/moved": (302, {"Location": "/ok"}, b""),
        "/big": (201, {}, b'{"code":"' + b"x" * 2000 + b'"}'),
        "/limited": (429, {"Retry-After": "60"}, b'{"code":"rate_limited"}'),
    }

    def do_POST(self):
        self.seen.append((self.path, dict(self.headers), self.rfile.read(int(self.headers["Content-Length"]))))
        status, headers, body = self.answers[self.path]
        self.send_response(status)
        for name, value in {**headers, "Content-Length": str(len(body))}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def test_transport_is_pinned_without_redirects(tmp_path, monkeypatch):
    pem = _certificate(tmp_path)
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(pem)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"https://localhost:{server.server_port}"
    for name in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    _Handler.seen.clear()
    try:
        # As shipped: a non-public address or plain HTTP is never contacted.
        assert transport.send("POST", f"{base}/ok", "c" * 43, b"{}") == transport.Result(error="network")
        assert transport.send("POST", f"http://localhost:{server.server_port}/ok", "c", b"{}").error == "network"
        assert not _Handler.seen

        # Test-only: let the real request reach loopback.
        monkeypatch.setattr(transport, "resolve_destination", partial(net.resolve_destination, allow_private=True))
        assert transport.send("POST", f"{base}/ok", "c" * 43, b"{}").error == "tls"  # Untrusted certificate.
        monkeypatch.setenv("SSL_CERT_FILE", str(pem))
        assert transport.send("POST", f"{base}/ok", "c" * 43, b"{}") == transport.Result(201, "accepted")
        path, headers, _ = _Handler.seen[-1]
        assert headers["Authorization"] == f"Bearer {'c' * 43}"
        assert headers["User-Agent"] == "openzev-installation-reporting/1"
        assert headers["Content-Type"] == "application/json"
        assert transport.send("POST", f"{base}/moved", "c" * 43, b"{}") == transport.Result(error="redirect")
        assert [seen[0] for seen in _Handler.seen] == ["/ok", "/moved"]  # Not followed.
        assert transport.send("POST", f"{base}/big", "c" * 43, b"{}") == transport.Result(status=201)
        assert transport.send("POST", f"{base}/limited", "c" * 43, b"{}") == transport.Result(
            429, "rate_limited", retry_after=60,
        )
        monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example.test:3128")
        monkeypatch.delenv("NO_PROXY", raising=False)
        monkeypatch.delenv("no_proxy", raising=False)
        assert transport.send("POST", f"{base}/ok", "c" * 43, b"{}").error == "proxy_required"
    finally:
        server.shutdown()
        server.server_close()
