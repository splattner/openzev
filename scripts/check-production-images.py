"""Smoke-test the three locally built openzev-smoke-* images with Docker."""
import base64
import gzip
import json
import re
import secrets
import socket
import subprocess
import time
import uuid
from contextlib import ExitStack
from datetime import datetime
from hashlib import sha256
from http.client import IncompleteRead
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

import yaml

from compose_postgres_smoke import prepare_database

ROOT = Path(__file__).resolve().parents[1]
CANARY = "OPENZEV_LOG_SECRET_6b22f11d"
IMPORT_PATHS = ("/api/v1/metering/import/csv/", "/api/v1/zev/zevs/import-archive/", "/api/v1/zev/zevs/inspect-archive/")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


HTTP = build_opener(NoRedirect)


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, timeout=90).strip()


def logs(container):
    return subprocess.check_output(["docker", "logs", container], stderr=subprocess.STDOUT, text=True, timeout=30)


def fingerprint(key):
    return "sha256-" + sha256(key.encode("ascii")).hexdigest()[:32]


def ecs_records(container, private_ids=()):
    output = logs(container)
    assert CANARY not in output, f"Secret leaked by {container}"
    assert "metrics-record-failed" not in output, f"Workload instrumentation failed in {container}"
    assert all(key not in output for key in private_ids), f"Client ID leaked by {container}"
    # Startup commands can also write ordinary text.
    records = [json.loads(line) for line in output.splitlines() if line.startswith("{")]
    assert records, f"No structured logs from {container}"
    for row in records:
        assert datetime.fromisoformat(row["@timestamp"]).tzinfo is not None
        assert row["ecs"]["version"] == "9.6.0"
        assert row["service"]["name"] == "openzev"
        assert row["log"]["logger"] and row["log"]["level"] and row["message"]
        if row["event"].get("action") == "access":
            duration = row["event"]["duration"]
            if row["log"]["logger"] == "nginx.access":
                response = row["http"]["response"]
                assert type(response["status_code"]) is int
                assert type(response["body"]["bytes"]) is int
                assert type(row["openzev"]["completed"]) is bool
                if duration is None:
                    continue
                assert duration % 1_000_000 == 0
            assert type(duration) is int and duration >= 0
    return records


def request(container, path="/", body=None, https=True, referer=False, request_id=None, accept_gzip=False,
            extra_headers=None, forwarded_for="192.0.2.1"):
    port = docker("port", container, "8000" if container.endswith("backend") else "8080").rsplit(":", 1)[1]
    headers = {"Host": "localhost", **(extra_headers or {})}
    if accept_gzip:
        headers["Accept-Encoding"] = "gzip"
    if referer:
        headers["Referer"] = f"https://localhost/signin/{CANARY}"
    if request_id:
        headers.update({
            "X-Request-ID": request_id, "User-Agent": CANARY,
            "Authorization": f"Bearer {CANARY}", "Cookie": f"sessionid={CANARY}",
        })
        forwarded_for = f"{CANARY}, {forwarded_for}"
    # Model the outer edge. Direct backend requests also stand in for nginx.
    if container.endswith("backend"):
        forwarded_for += ", 127.0.0.1"
    headers["X-Forwarded-For"] = forwarded_for
    if https:
        headers["X-Forwarded-Proto"] = "https"
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = Request(f"http://127.0.0.1:{port}{path}", data=body, headers=headers)
    try:
        response = HTTP.open(req, timeout=5)
    except HTTPError as error:
        response = error
    with response:
        return response.status, response.headers, response.read()


def check_upload_limit(name, path):
    # Ask nginx to accept the maximum body without sending it to an unauthenticated view.
    port = docker("port", name, "8080").rsplit(":", 1)[1]
    limit = 50 * 1024**2
    with socket.create_connection(("127.0.0.1", int(port)), timeout=5) as conn:
        conn.sendall((
            f"POST {path} HTTP/1.1\r\nHost: localhost\r\nX-Forwarded-Proto: https\r\n"
            f"X-Forwarded-For: 192.0.2.1\r\nExpect: 100-continue\r\nContent-Length: {limit}\r\n\r\n"
        ).encode())
        with conn.makefile("rb") as response:
            assert response.readline().startswith(b"HTTP/1.1 100 "), (name, path)
    check_private_response(name, path, 413, body=b"",
                           extra_headers={"Expect": "100-continue", "Content-Length": str(limit + 1)},
                           expected_json={"detail": "File too large."})


def check_private_response(name, path, expected, expected_json=None, *, return_json=False, **kwargs):
    status, headers, body = request(name, path, **kwargs)
    # A proxy must not append a second, potentially conflicting cache policy.
    policies = headers.get_all("Cache-Control")
    route = path.partition("?")[0].replace(CANARY, "<token>")
    details = (name, route, status, expected, policies)
    assert status == expected and policies == ["private, no-store"], details
    for header in ("Expires", "CDN-Cache-Control", "Surrogate-Control", "X-Accel-Expires"):
        assert header not in headers, (*details, header)
    if expected_json is not None:
        assert json.loads(body) == expected_json, details
    return json.loads(body) if return_json else headers


def check_browser_headers(headers):
    assert headers.get_all("X-Content-Type-Options") == ["nosniff"]
    assert headers.get_all("Referrer-Policy") == ["no-referrer"]
    assert len(headers.get_all("Content-Security-Policy", [])) == 1
    directives = headers["Content-Security-Policy"].split("; ")
    assert sorted(directives) == sorted([
        "default-src 'none'", "base-uri 'none'", "object-src 'none'", "frame-ancestors 'none'",
        "form-action 'self'", "script-src 'self'", "worker-src 'none'", "style-src 'self' 'unsafe-inline'",
        "font-src 'self'", "img-src 'self' data: https:", "frame-src blob:", "connect-src 'self'",
    ]), directives
    # Only the outer TLS terminator knows the transport of a static request.
    assert "Strict-Transport-Security" not in headers


def check_api_headers(headers):
    assert headers.get_all("Strict-Transport-Security") == ["max-age=31536000"]
    assert headers.get_all("X-Content-Type-Options") == ["nosniff"]
    assert headers.get_all("Referrer-Policy") == ["same-origin"]
    assert len(headers.get_all("Content-Security-Policy", [])) == 1
    assert set(headers["Content-Security-Policy"].split("; ")) == {
        "frame-ancestors 'none'", "base-uri 'none'", "object-src 'none'",
    }


def csrf_headers(name):
    status, headers, payload = request(name, "/api/v1/auth/csrf/")
    assert status == 200 and headers.get_all("Cache-Control") == ["private, no-store"]
    cookie = next(value for value in headers.get_all("Set-Cookie") if value.startswith(("__Host-csrftoken=", "csrftoken=")))
    return {
        "Origin": "https://localhost", "Cookie": cookie.split(";", 1)[0],
        "X-CSRFToken": json.loads(payload)["csrfToken"],
    }


def check_impersonation(proxy, backend, prefix):
    # Exercise a response larger than nginx's default 4 KiB on Linux. Both
    # pairs of JWTs carry the account holders' JSON-escaped display names.
    password = uuid.uuid4().hex
    target, recovery_code = docker("exec", backend, "python", "-c", """
import django, pyotp, sys
django.setup()
from django.utils import timezone
from accounts.mfa import issue_recovery_codes
from accounts.models import TotpDevice, User
admin = User.objects.create_user('smoke-admin', password=sys.argv[1], role='admin', first_name='Σ' * 70)
device = TotpDevice(user=admin, confirmed_at=timezone.now())
device.set_secret(pyotp.random_base32())
device.save()
member = User.objects.create_user('smoke-member', first_name='Λ' * 70)
print(member.pk, issue_recovery_codes(admin)[0])
""", password).splitlines()[-1].split()
    challenge = check_private_response(
        proxy, "/api/v1/auth/token/", 200, return_json=True, extra_headers=csrf_headers(proxy),
        body=json.dumps({"username": "smoke-admin", "password": password}).encode(),
    )
    assert challenge["mfa_required"]
    login = check_private_response(
        proxy, "/api/v1/auth/token/mfa/", 200, extra_headers=csrf_headers(proxy),
        body=json.dumps({"mfa_token": challenge["mfa_token"], "code": recovery_code}).encode(),
    )
    cookies = SimpleCookie()
    for header in login.get_all("Set-Cookie"):
        cookies.load(header)
    headers = check_private_response(proxy, f"/api/v1/auth/users/{int(target)}/impersonate/", 200, body=b"{}",
                                     extra_headers={
                                         "Cookie": "; ".join(f"{k}={v.value}" for k, v in cookies.items()),
                                         "X-CSRFToken": cookies[prefix + "csrftoken"].value,
                                         "Origin": "https://localhost",
                                     })
    check_api_headers(headers)
    issued = headers.get_all("Set-Cookie")
    assert sum(map(len, issued)) > 4096
    for name in ("openzev_access", "openzev_refresh", "openzev_admin_access", "openzev_admin_refresh", "csrftoken"):
        assert any(cookie.startswith(prefix + name + "=") for cookie in issued)


def check_frontend_assets(name):
    for path in ("/", "/index.html", "/participants", "/login"):
        status, headers, html = request(name, path)
        check_browser_headers(headers)
        assert status == 200 and headers.get("Cache-Control") == "no-cache", (name, path, status, dict(headers))

    for extension, types in (("js", {"text/javascript", "application/javascript"}), ("css", {"text/css"})):
        paths = re.findall(rf'(?:src|href)="(/assets/[^"]+\.{extension})"', html.decode())
        assert paths, (name, "no entry asset", extension)
        for path in paths:
            status, headers, plain = request(name, path)
            check_browser_headers(headers)
            assert headers.get_content_type() in types, (path, headers.get("Content-Type"))
            assert status == 200 and not headers.get("Content-Encoding"), (name, path, status, dict(headers))
            if len(plain) < 1024:
                continue
            status, headers, compressed = request(name, path, accept_gzip=True)
            check_browser_headers(headers)
            details = (name, path, status, dict(headers))
            assert status == 200 and headers.get("Content-Encoding") == "gzip", details
            assert "Accept-Encoding" in headers.get("Vary", ""), details
            assert headers.get_all("Cache-Control") == ["public, max-age=31536000, immutable"], details
            assert len(compressed) < len(plain) and gzip.decompress(compressed) == plain, details
            break
        else:
            raise AssertionError((name, "no gzip-eligible entry asset", paths))

    for path, expected in (("/favicon.svg", 200), ("/assets/missing.js", 404), ("/assets/missing-12345678.js", 404)):
        status, headers, _ = request(name, path)
        check_browser_headers(headers)
        assert status == expected and "immutable" not in headers.get("Cache-Control", ""), (name, path, status, dict(headers))


def wait_for(container, path, status, timeout=60):
    deadline = time.monotonic() + timeout
    while True:
        try:
            actual = request(container, path, referer=True)[0]
        except (URLError, TimeoutError, ConnectionError):
            actual = None
        if actual == status:
            return
        assert time.monotonic() < deadline, f"{container} answered {actual}, not {status}:\n{logs(container)}"
        time.sleep(0.5)


def check_worker_logs(worker, key, parent, child, unrelated):
    rows = ecs_records(worker, [key])
    for task_id, expected in (
        (parent, ["task-retry", "task-succeeded"]),
        (child, ["task-succeeded"]),
        (unrelated, ["task-succeeded"]),
    ):
        events = [row for row in rows if row.get("openzev", {}).get("task_id") == task_id
                  and row["event"].get("action", "").startswith("task-")]
        assert [row["event"]["action"] for row in events] == expected
        for row in events:
            if task_id == unrelated:
                assert "http" not in row
                assert row["openzev"]["correlation_id"] == task_id
            else:
                assert row["http"]["request"]["id"] == fingerprint(key)
                assert row["openzev"]["correlation_id"] == fingerprint(key)
        assert events[-1]["event"]["outcome"] == "success"
        assert type(events[-1]["event"]["duration"]) is int
        if task_id != parent:
            assert events[-1]["openzev"]["task_name"] == "accounts.tasks.cleanup_expired_oauth_tokens"


def check_truncated_response(proxy):
    # Stand in for the missing Gunicorn with a one-shot upstream. Send more than
    # nginx's buffer before closing short of the advertised Content-Length.
    docker("exec", "-d", proxy, "python", "-c", """
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
class Truncated(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Length', '262144')
        self.end_headers()
        self.wfile.write(b'x' * 131072)

    def log_message(self, *args):
        pass

with HTTPServer(('127.0.0.1', 8000), Truncated) as server:
    Path('/tmp/upstream-ready').touch()
    server.handle_request()
""")
    docker("exec", proxy, "sh", "-c", "until test -f /tmp/upstream-ready; do sleep 0.1; done")
    try:
        request(proxy, f"/api/truncated/?token={CANARY}", referer=True)
    except IncompleteRead as exc:
        assert exc.partial
    else:
        raise AssertionError("Expected a truncated HTTP response")


def check_metrics(network, name, port=9100, path="/metrics", role="instance"):
    # Scrape from a peer on the private network. No host mapping, even in tests.
    assert f"{port}/tcp" not in docker("port", name)
    readings = docker(
        "run", "--rm", "--network", network, "-v", f"{ROOT / 'scripts/metrics_probe.py'}:/metrics_probe.py:ro",
        "openzev-smoke-backend", "python", "/metrics_probe.py", f"http://{name}:{port}", path, CANARY, role,
    )
    assert CANARY not in logs(name)
    return json.loads(readings)


def stop_cleanly(name):
    docker("stop", name)
    assert docker("inspect", "-f", "{{.State.ExitCode}}", name) == "0", logs(name)


STOP_CHILD = """
import os, signal, sys, time
from pathlib import Path

pid, = [pid for pid in Path("/proc/1/task/1/children").read_text().split()
        if int(pid) != os.getpid() and sys.argv[1].encode() in Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\\0")]
os.kill(int(pid), signal.SIGTERM)
deadline = time.monotonic() + 30
while Path(f"/proc/{pid}").exists():
    assert time.monotonic() < deadline, "Child did not stop"
    time.sleep(0.1)
"""


def stop_exporter(name):
    docker("exec", name, "python", "-c", STOP_CHILD, "run_metrics_server")
    assert request(name, "/api/v1/auth/token/")[0] == 405, logs(name)


def check_required_process(name, argument, program):
    # Even a clean exit must fail the container, or nothing would restart it.
    # Detached, because the container can stop before the command returns.
    docker("exec", "-d", name, "python", "-c", STOP_CHILD, argument)
    assert docker("wait", name) == "1", logs(name)
    assert f"{program} stopped with status 0. Stopping the container." in logs(name), logs(name)
    docker("start", name)
    wait_for(name, "/api/v1/auth/token/", 405)


def address(name):
    return docker("inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", name)


def check_writer_startup():
    image = "openzev-smoke-backend"
    # The original web invocation must still migrate a fresh database.
    docker("run", "--rm", "-e", "DEBUG=True", "-e", "SECRET_KEY=smoke", "-e", "DATABASE_URL=sqlite:////tmp/test.db",
           image, "/start-web.sh", "python", "manage.py", "migrate", "--check")
    for capacity in (64, 2):
        print(docker("run", "--rm", "--tmpfs", f"/run/openzev-metrics:rw,size={capacity}m,mode=1777",
                     "-e", "PROMETHEUS_MULTIPROC_DIR=/run/openzev-metrics",
                     "-v", f"{ROOT / 'scripts/workload_storage_probe.py'}:/app/workload_storage_probe.py:ro",
                     "--entrypoint", "/start-web.sh", image, "--workload", "python", "workload_storage_probe.py",
                     str(capacity)))


def start_reader(cleanup, prefix, network):
    shards = docker("volume", "create", f"{prefix}-shards")
    cleanup.callback(docker, "volume", "rm", shards)
    mount = f"{shards}:/run/openzev-metrics"
    directory = "PROMETHEUS_MULTIPROC_DIR=/run/openzev-metrics"
    image = "openzev-smoke-backend"
    docker("run", "--rm", "--user", "root", "-v", mount, image, "sh", "-c",
           "chown 10001:10001 /run/openzev-metrics && touch /run/openzev-metrics/counter_123.db")
    # Even failed cleanup must launch the application as the normal image user.
    docker("run", "--rm", "-v", f"{mount}:ro", "-e", directory, "--entrypoint", "/start-web.sh",
           image, "--workload", "sh", "-c", 'test "$(id -u)" = 10001 && test -z "$PROMETHEUS_MULTIPROC_DIR"')
    sidecar = f"{prefix}-reader"
    docker("run", "-d", "--name", sidecar, "--network", network, "-e", "METRICS_ENABLED=true",
           "-e", directory, "-v", f"{mount}:ro", image, "python", "-m", "metrics_http")
    cleanup.callback(docker, "rm", "-f", sidecar)
    return sidecar, ["-v", mount, "-e", directory]


def check_writer_restart(network, sidecar, mount):
    # The same reader survives the writer. Stale counters must never look live.
    scrape = ("from http.client import HTTPConnection; "
              f"c = HTTPConnection('{sidecar}', 9100, timeout=10); c.request('GET', '/metrics'); r = c.getresponse(); ")
    docker("exec", sidecar, "python", "-c", scrape + "assert r.status == 503")
    docker("run", "--rm", "--network", network, *mount, "--entrypoint", "/start-web.sh", "openzev-smoke-backend",
           "--workload", "python", "-c", scrape + "assert r.status == 200 and r.read() == b''")


def start_celery(cleanup, image, name, role, options):
    command = ["celery", "-A", "config", "--quiet", role]
    flags = ["-e", "METRICS_ENABLED=true"]
    if role == "worker":
        command += ["--concurrency=1", f"--hostname={name}", "--include=logging_probe"]
        flags += ["-v", f"{ROOT / 'scripts/logging_probe.py'}:/app/logging_probe.py:ro"]
    docker("run", "-d", "--name", name, *options, *flags, f"openzev-smoke-{image}", *command)
    cleanup.callback(docker, "rm", "-f", name)
    deadline = time.monotonic() + 60
    marker = "Worker ready" if role == "worker" else "Scheduler ready"
    while marker not in logs(name):
        assert docker("inspect", "-f", "{{.State.Running}}", name) == "true", logs(name)
        assert time.monotonic() < deadline, f"{name} did not start:\n{logs(name)}"
        time.sleep(0.5)
    assert docker("exec", name, "id", "-u") == "10001"
    assert docker("exec", name, "id", "-g") == "10001"
    docker("exec", name, "sh", "-c", "test ! -w /app/config/settings.py")


def main():
    deployment = yaml.safe_load((ROOT / "deploy/docker-compose.yml").read_text())
    postgres_image = deployment["services"]["db"]["image"]
    check_writer_startup()
    prefix = f"openzev-smoke-{uuid.uuid4().hex[:10]}"
    with ExitStack() as cleanup:
        network = docker("network", "create", prefix)
        cleanup.callback(docker, "network", "rm", network)
        # Only disposable smoke containers and the test driver share this network.
        subnet = docker("network", "inspect", "-f", "{{(index .IPAM.Config 0).Subnet}}", network)
        cache = f"{prefix}-valkey"
        docker("run", "-d", "--name", cache, "--network", network,
               "--network-alias", "valkey", "valkey/valkey:9-alpine")
        cleanup.callback(docker, "rm", "-f", cache)
        containers = []
        access_ids = {}
        celery_options = {}
        for component in ("backend", "fullstack", "frontend", "compose"):
            name = f"{prefix}-{component}"
            image = f"openzev-smoke-{'frontend' if component == 'compose' else component}"
            options = ["--network", network, "-p", f"127.0.0.1::{'8000' if component == 'backend' else '8080'}"]
            if component == "backend":
                options += ["--network-alias", "backend"]
            if component in ("backend", "fullstack"):
                volume = docker("volume", "create", name)
                cleanup.callback(docker, "volume", "rm", volume)
                options += ["-v", f"{volume}:/app/media"]
                if component == "fullstack":
                    docker("run", "--rm", "--user", "root", "-v", f"{volume}:/app/media", "--entrypoint", "sh", image,
                           "-c", "chown 0:0 /app/media; echo existing > /app/media/existing.txt")
                    docker("run", "--rm", "-v", f"{volume}:/app/media", "--entrypoint", "sh", image,
                           "-c", "test ! -w /app/media")
                    docker("run", "--rm", "--user", "root", "-v", f"{volume}:/app/media", "--entrypoint", "chown", image,
                           "-R", "10001:10001", "/app/media")
                environment = {
                    "DJANGO_SETTINGS_MODULE": "config.settings", "DEBUG": "True", "DATABASE_URL": "sqlite:////app/media/smoke.sqlite3",
                    "NUM_PROXIES": "2", "TRUSTED_PROXY_CIDRS": f"127.0.0.1,{subnet}",
                    "SECURE_SSL_REDIRECT": "True", "SECURE_HSTS_SECONDS": "31536000",
                    "INVOICE_LINK_THROTTLE_RATE": "1/hour",
                    "LOG_FORMAT": "json", "SECRET_KEY": CANARY,
                    "JWT_SIGNING_KEY": f"{CANARY}-{secrets.token_urlsafe(32)}",
                    "MFA_ENCRYPTION_KEYS": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
                    "GUNICORN_WORKERS": "1", "ALLOWED_HOSTS": "localhost,127.0.0.1",
                    "CACHE_URL": "redis://valkey:6379/1",
                    "CELERY_BROKER_URL": "redis://valkey:6379/0",
                }
                if component == "backend":
                    origin = "https://openzev.example.com"
                    environment.update({
                        "DEBUG": "False",
                        "SECRET_KEY": secrets.token_hex(32),
                        "JWT_SIGNING_KEY": secrets.token_urlsafe(50),
                        "ALLOWED_HOSTS": "localhost,openzev.example.com",
                        "FRONTEND_URL": origin,
                        "CSRF_TRUSTED_ORIGINS": origin,
                        "WEBAUTHN_RP_ID": "openzev.example.com",
                        "WEBAUTHN_ORIGIN": origin,
                        "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
                        "EMAIL_HOST": "smtp.example.com",
                        "DEFAULT_FROM_EMAIL": "noreply@example.com",
                    })
                    env_args = prepare_database(cleanup, docker, network, environment, postgres_image)
                else:
                    env_args = [arg for key, value in environment.items() for arg in ("-e", f"{key}={value}")]
                options += env_args
                celery_options[component] = ["--network", network, "-v", f"{volume}:/app/media", *env_args]
                if component == "backend":
                    options += ["-e", "METRICS_ENABLED=true", "-e", "METRICS_WORKLOADS_ENABLED=true"]
                else:
                    fullstack_options = options
            if component == "compose":
                options += ["-v", f"{ROOT / 'frontend/nginx.compose.conf'}:/etc/nginx/conf.d/default.conf:ro"]
            docker("run", "-d", "--name", name, *options, image)
            cleanup.callback(docker, "rm", "-f", name)
            containers.append(name)
            if component == "frontend":
                wait_for(name, "/", 200, timeout=90)
            else:
                wait_for(name, "/api/v1/auth/token/", 405, timeout=90)
            assert docker("exec", name, "id", "-u") == "10001"
            assert docker("exec", name, "id", "-g") == "10001"
            immutable = "/app/config/settings.py" if component in ("backend", "fullstack") else "/usr/share/nginx/html/index.html"
            docker("exec", name, "sh", "-c", f"test ! -w {immutable}")
            if component != "backend":
                docker("exec", name, "sh", "-c", "test ! -w /etc/nginx/conf.d/default.conf")
                check_frontend_assets(name)
                # Exercise the error_page redirect. nginx rejects the declared size before the upload starts.
                headers = check_private_response(
                    name, "/api/v1/auth/token/", 413, body=b"",
                    extra_headers={"Expect": "100-continue", "Content-Length": str(10 * 1024**2 + 1)},
                    expected_json={"detail": "File too large."},
                )
                check_browser_headers(headers)
                token_paths = [
                    "/signin/", "/i/invoice", "/join/participant",
                    f"/signin/{CANARY}", f"/SIGNIN/{CANARY}", f"/SiGnIn/{CANARY}",
                    f"/i/invoice?s={CANARY}", f"/I/invoice?s={CANARY}", f"/JoIn/participant?token={CANARY}",
                    f"/VeRiFy-EmAiL?token={CANARY}", f"/reset-password?token={CANARY}",
                    f"/ReSeT-PaSsWoRd?token={CANARY}", f"/CoNfIrM-EmAiL-ChAnGe?token={CANARY}",
                    f"/OaUtH/CaLlBaCk?code={CANARY}",
                ]
                for path in token_paths:
                    headers = check_private_response(name, path, 200)
                    check_browser_headers(headers)
                docker("exec", "--user", "root", name, "mv", "/usr/share/nginx/html/index.html", "/tmp/smoke-index.html")
                try:
                    for path in token_paths:
                        headers = check_private_response(name, path, 404)
                        check_browser_headers(headers)
                finally:
                    docker("exec", "--user", "root", name, "mv", "/tmp/smoke-index.html", "/usr/share/nginx/html/index.html")
            if component in ("fullstack", "compose"):
                for path in IMPORT_PATHS:
                    check_upload_limit(name, path)
                    check_private_response(name, path, 401, body=b"")
            if component in ("backend", "fullstack", "compose"):
                check_api_headers(check_private_response(name, "/api/v1/auth/oauth/providers/", 200))
                headers = check_private_response(name, "/api/v1/auth/token/", 301, https=False)
                assert "Strict-Transport-Security" not in headers
                headers = check_private_response(name, f"/api/v1/auth/token/?token={CANARY}", 405, referer=True)
                check_api_headers(headers)
                if component == "compose":
                    check_impersonation(name, containers[0], "__Host-")
                elif component == "fullstack":
                    check_impersonation(name, name, "")
                # All images share Valkey and allow one invoice request per IP per hour.
                # Keep these independent probes separate from the throttle check below.
                for offset, resource in enumerate(("", "pdf/", "charts/"), start=1):
                    check_private_response(name, f"/api/v1/public/invoices/prefix/{resource}", 404,
                                           forwarded_for=f"198.51.100.{10 * len(containers) + offset}",
                                           extra_headers={"Authorization": f"Bearer {CANARY}"})
                check_private_response(name, "/api/v1/public/magic-link/request/", 202,
                                       forwarded_for=f"198.51.100.{10 * len(containers)}",
                                       body=json.dumps({"prefix": "prefix", "s": CANARY}).encode())
                key = str(uuid.uuid4())
                access_ids[key] = containers[0] if component == "compose" else name
                check_private_response(name, f"/api/missing/{CANARY}/?secret={CANARY}", 404,
                                       referer=True, request_id=key)
                body = json.dumps({"unused": "x" * 65536}).encode()
                path = "/api/v1/public/magic-link/consume/"
                check_private_response(name, path, 403, body=body)
                csrf = csrf_headers(name)
                # Distinct addresses per component because they share Valkey.
                client = f"192.0.2.{10 + len(containers)}"
                other = f"192.0.2.{20 + len(containers)}"
                check_private_response(name, path, 400, body=body, extra_headers=csrf, forwarded_for=client)
                check_private_response(name, path, 429, body=b"{}", extra_headers=csrf, forwarded_for=f"198.51.100.7, {client}")
                check_private_response(name, path, 400, body=b"{}", extra_headers=csrf, forwarded_for=other)
                check_private_response(name, path, 301, body=b"{}", extra_headers=csrf, forwarded_for="invalid")
            if component in ("fullstack", "compose"):
                # Even with multipart overhead, a 10 MiB upload reaches authentication.
                check_private_response(name, "/api/v1/inbox/documents/", 401,
                                       body=b" " * (10 * 1024**2 + 1024))
            if component in ("backend", "fullstack"):
                docker("exec", name, "test", "-S", "/tmp/gunicorn.ctl")
                docker("exec", name, "python", "manage.py", "migrate", "--check")
                assert request(name, "/api/v1/auth/oauth/providers/")[0] == 200
                docker("exec", name, "python", "-c",
                       "import django; django.setup(); from invoices.pdf_render import render_pdf; "
                       "from django.core.files.storage import default_storage; "
                       "from django.core.files.base import ContentFile; "
                       "from inbox.uploads import validated_upload; "
                       "assert default_storage.save('exports/private.zip', ContentFile(b'private-archive')) == 'exports/private.zip'; "
                       "pdf = ContentFile(render_pdf('<p>Smoke</p>'), name='smoke.pdf'); "
                       "default_storage.save('smoke.pdf', ContentFile(validated_upload(pdf, zev_id=None)))")
                if component == "fullstack":
                    assert docker("exec", name, "cat", "/app/media/existing.txt") == "existing"
                    docker("exec", name, "python", "-c",
                           "import socket; s = socket.socket(); assert s.connect_ex(('127.0.0.1', 9100)) != 0")
                else:
                    # Only the test producer creates a queue. Exercise a non-default priority.
                    assert check_metrics(network, name, role="web") == {"workers_responding": 0, "queue_depth": 0}
                    pending = docker("exec", name, "python", "-c",
                                     "import django; django.setup(); from accounts.tasks import cleanup_expired_oauth_tokens; "
                                     "print(cleanup_expired_oauth_tokens.apply_async(priority=6).id)")
                    assert check_metrics(network, name, role="web") == {"workers_responding": 0, "queue_depth": 1}

        # A proxy can serve the SPA at this URL. It must never return the ZIP.
        for name in containers:
            assert b"private-archive" not in request(name, "/media/exports/private.zip")[2], name
            status, _, body = request(name, "/metrics")
            assert b"openzev_invoice_emails" not in body and b"# HELP" not in body, name
            assert status == (404 if name.endswith("backend") else 200), name

        for image in ("backend", "fullstack"):
            worker = f"{prefix}-{image}-worker"
            if image == "fullstack":
                sidecar, mount = start_reader(cleanup, prefix, network)
            for role in ("worker", "beat"):
                name = f"{prefix}-{image}-{role}"
                flags = ["-e", "METRICS_WORKLOADS_ENABLED=true"] if image == "backend" else []
                if image == "fullstack" and role == "worker":
                    flags = mount
                start_celery(cleanup, image, name, role, [*celery_options[image], *flags])
                if image == "backend" and role == "worker":
                    docker("exec", worker, "python", "-c",
                           "import django, sys; django.setup(); from accounts.tasks import cleanup_expired_oauth_tokens; "
                           "cleanup_expired_oauth_tokens.AsyncResult(sys.argv[1]).get(timeout=20)", pending)
                    assert check_metrics(network, containers[0], role="web") == {"workers_responding": 1, "queue_depth": 0}
            key = str(uuid.uuid4())
            ids = docker("exec", worker, "python", "-c",
                         "import django, json; django.setup(); from logging_probe import publish; "
                         f"print(json.dumps(publish('{key}', '{CANARY}')))")
            for role in ("beat", "worker"):
                name = f"{prefix}-{image}-{role}"
                if image == "backend":
                    check_metrics(network, name, role=role)
                    stop_cleanly(name)
                else:
                    if role == "worker":
                        check_metrics(network, sidecar, role=role)
                    docker("exec", name, "python", "-c",
                           "import socket; s = socket.socket(); assert s.connect_ex(('127.0.0.1', 9100)) != 0")
                    docker("stop", name)
            if image == "fullstack":
                check_writer_restart(network, sidecar, mount)
                stop_cleanly(sidecar)
            assert any(row["event"].get("action") == "beat-ready" for row in ecs_records(f"{prefix}-{image}-beat"))
            check_worker_logs(worker, key, *json.loads(ids.splitlines()[-1]))

        # Keep nginx running while its upstream fails; ordinary errors must remain visible.
        # The fullstack container stops with its Gunicorn, so run its nginx alone.
        backend, fullstack, _, compose = containers
        backend_address = address(backend)
        stop_cleanly(backend)
        proxy = f"{prefix}-fullstack-proxy"
        docker("run", "-d", "--name", proxy, "--network", network, "-p", "127.0.0.1::8080",
               "openzev-smoke-fullstack", "nginx", "-g", "daemon off;")
        cleanup.callback(docker, "rm", "-f", proxy)
        containers.append(proxy)
        wait_for(proxy, "/", 200)
        for name in (proxy, compose):
            wait_for(name, f"/api/v1/public/invoices/prefix/?s={CANARY}", 502)
            check_browser_headers(check_private_response(
                name, "/api/v1/public/invoices/prefix/pdf/", 502,
                extra_headers={"Authorization": f"Bearer {CANARY}"},
            ))
            check_browser_headers(check_private_response(name, f"/api/v1/auth/token/?s={CANARY}", 502, referer=True))
        for path in IMPORT_PATHS:
            check_browser_headers(check_private_response(proxy, path, 502))
        check_truncated_response(proxy)
        for name in containers:
            access = [row for row in ecs_records(name, access_ids) if row["event"].get("action") == "access"]
            for key, target in access_ids.items():
                if target == name:
                    event, = [row for row in access if row["http"].get("request", {}).get("id") == fingerprint(key)]
                    assert event["log"]["logger"] == "gunicorn.access"
                    assert event["http"]["request"]["method"] == "GET"
                    assert event["http"]["response"]["status_code"] == 404
            nginx = [row for row in access if row["log"]["logger"] == "nginx.access"]
            if name != backend:
                assert any(row["http"]["response"]["status_code"] == 200
                           and row["openzev"]["completed"] and type(row["event"]["duration"]) is int
                           for row in nginx)
            if name == proxy:
                incomplete = [row for row in nginx if not row["openzev"]["completed"]]
                assert any(row["http"]["response"]["status_code"] == 200
                           and row["http"]["response"]["body"]["bytes"] == 131072
                           and row["log"]["level"] == "WARNING" for row in incomplete), incomplete
            if name in (proxy, compose):
                assert any(row["http"]["response"]["status_code"] == 502
                           and row["log"]["level"] == "ERROR" for row in nginx)
                assert not any(row["http"]["response"]["status_code"] == 405 for row in nginx)

        # The backend returns with another address. The running nginx must follow it.
        docker("start", backend)
        wait_for(backend, "/api/v1/auth/token/", 405)
        assert address(backend) != backend_address
        wait_for(compose, "/api/v1/auth/token/", 405)

        # Reuse the fullstack SQLite database for the opt-in and bind checks.
        check_required_process(fullstack, "config.wsgi:application", "gunicorn")
        stop_cleanly(fullstack)
        name = f"{prefix}-metrics-fullstack"
        docker("run", "-d", "--name", name, *fullstack_options, "-e", "METRICS_ENABLED=1",
               "-e", "METRICS_PORT=9123", "-e", "METRICS_PATH=/ops/scrape", "-e", "RUN_CELERY_IN_APP=1",
               "openzev-smoke-fullstack")
        cleanup.callback(docker, "rm", "-f", name)
        check_metrics(network, name, 9123, "/ops/scrape")
        assert b"# HELP" not in request(name, "/ops/scrape")[2]
        stop_exporter(name)
        check_required_process(name, "worker", "celery")
        check_required_process(name, "config.wsgi:application", "gunicorn")
        stop_cleanly(name)

        # Occupy the configured port before starting the real web entry point.
        name = f"{prefix}-metrics-conflict"
        docker("run", "-d", "--name", name, *fullstack_options, "-e", "METRICS_ENABLED=true",
               "openzev-smoke-fullstack", "sh", "-c", "python -m http.server 9100 & exec /start-fullstack.sh")
        cleanup.callback(docker, "rm", "-f", name)
        deadline = time.monotonic() + 60
        while "Cannot bind the metrics listener" not in logs(name):
            assert time.monotonic() < deadline, logs(name)
            time.sleep(0.25)
        wait_for(name, "/api/v1/auth/token/", 405)
        stop_cleanly(name)

        # The standalone exporter uses the production backend's PostgreSQL settings.
        name = f"{prefix}-metrics"
        docker("run", "-d", "--name", name, *celery_options["backend"],
               "-e", "METRICS_ENABLED=true", "openzev-smoke-backend", "python", "manage.py", "run_metrics_server")
        cleanup.callback(docker, "rm", "-f", name)
        check_metrics(network, name)
        docker("stop", cache)
        assert check_metrics(network, name) == {"workers_responding": None, "queue_depth": None}
        stop_cleanly(name)
    print("Non-root startup, task execution, media migration/PDF writes, transport, uploads, logging and private metrics checks passed.")


if __name__ == "__main__":
    main()
