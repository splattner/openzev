"""Production Compose stacks must recover from a crash, a Docker restart or a reboot.

Docker skips ``on-failure`` containers after a daemon restart, and it never
restarts a container because it is unhealthy. The policy and the start script
bring the stack back. The health check only reports whether requests are served.
"""

import os
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

import pytest
import yaml
from django.test import TestCase, override_settings
from testing.helpers import trusted_proxies

import compose_postgres

REPO_ROOT = Path(__file__).resolve().parents[2]
# File: the service answering API requests and the port its probe must use.
# The fullstack port is nginx, so the probe covers both processes.
STACKS = {
    "docker-compose.yml": ("backend", 8000),
    "docker-compose.fullstack.yml": ("app", 8080),
    "deploy/docker-compose.yml": ("app", 8080),
}


def load_services(name):
    return yaml.safe_load((REPO_ROOT / name).read_text(encoding="utf-8"))["services"]


@pytest.mark.parametrize("name", STACKS)
def test_compose_separates_database_credentials(name):
    stack = yaml.safe_load((REPO_ROOT / name).read_text())
    services = stack["services"]
    admin, migrate, runtime = "openzev", "openzev_migrate", "openzev_runtime"
    folder = "${OPENZEV_DB_SECRETS_DIR:-.db-secrets}" if name == "docker-compose.yml" else "./.db-secrets"
    for role in (admin, migrate, runtime):
        assert stack["secrets"][role] == {"file": f"{folder}/{role}"}
    db = services["db"]
    assert db["secrets"] == [admin]
    assert db["environment"]["POSTGRES_PASSWORD_FILE"] == "/run/secrets/openzev"
    assert "POSTGRES_PASSWORD" not in db["environment"]
    assert "127.0.0.1" in db["healthcheck"]["test"]  # Ignore the socket-only init server.
    setup = services["bootstrap"]
    assert setup["secrets"] == [admin, migrate, runtime]
    assert not any(key in setup for key in ("env_file", "environment", "volumes"))
    assert setup["depends_on"]["db"]["condition"] == "service_healthy"
    assert set(services["migrate"]["depends_on"]) == {"bootstrap"}
    for service in (STACKS[name][0], "worker", "beat", "migrate"):
        definition = services[service]
        role, dependency = (migrate, "bootstrap") if service == "migrate" else (runtime, "migrate")
        assert definition["secrets"] == [role]
        assert definition["environment"]["DATABASE_URL"] == f"postgres://{role}@db:5432/openzev"
        assert definition["environment"]["OPENZEV_COMPOSE_DB"] == "true"
        assert definition["depends_on"][dependency]["condition"] == "service_completed_successfully"


@pytest.mark.parametrize("url", [
    "sqlite:///:memory:", "postgres://db/openzev", "postgres://openzev@db/openzev",
    "postgres://openzev_runtime:embedded@db/openzev",
    "postgres://openzev_runtime@db/openzev?password=embedded",
])
def test_compose_refuses_unexpected_database_urls(url):
    result = subprocess.run(
        [sys.executable, "-c", "import config.settings"],
        env={**os.environ, "DEBUG": "true", "OPENZEV_COMPOSE_DB": "true", "DATABASE_URL": url},
        cwd=REPO_ROOT / "backend", capture_output=True, text=True, timeout=15,
    )
    assert result.returncode and "ImproperlyConfigured: Expected a Compose PostgreSQL role" in result.stderr
    assert "embedded" not in result.stderr


def test_connection_errors_do_not_echo_server_text_or_suggest_rotation():
    with patch("compose_postgres.psycopg2.connect", side_effect=compose_postgres.psycopg2.OperationalError("private")):
        with pytest.raises(SystemExit, match="Cannot connect") as err:
            compose_postgres.connect("openzev", "secret")
        assert "private" not in str(err.value)


def test_bad_secrets_stop_setup_before_database_access(tmp_path, monkeypatch):
    monkeypatch.setattr(compose_postgres, "SECRETS", tmp_path)
    with patch.object(compose_postgres, "connect") as connect:
        with pytest.raises(SystemExit, match="Cannot read"):
            compose_postgres.bootstrap("bootstrap")
        for bad in ("", "openzev", "a" * 63, "b" * 64 + "\nextra"):
            (tmp_path / "openzev").write_text(bad)
            with pytest.raises(SystemExit, match="openssl rand"):
                compose_postgres.bootstrap("bootstrap")
        for name in ("openzev", *compose_postgres.ROLES):
            (tmp_path / name).write_text("a" * 64 + "\n")
        with pytest.raises(SystemExit, match="distinct"):
            compose_postgres.bootstrap("bootstrap")
        for i, name in enumerate(("openzev", *compose_postgres.ROLES)):
            (tmp_path / name).write_text(str(i) * 64)
        compose_postgres.bootstrap("check")
        connect.assert_not_called()


def test_demo_keeps_separate_passwords_on_repeat_start(tmp_path):
    script = tmp_path / "scripts/start-demo-environment.sh"
    script.parent.mkdir()
    shutil.copy(REPO_ROOT / "scripts/start-demo-environment.sh", script)
    (tmp_path / "backend").mkdir()
    (tmp_path / "backend/.env.example").write_text("DEBUG=True\n")
    fake = tmp_path / "compose"
    fake.write_text('#!/bin/sh\necho "$COMPOSE_PROJECT_NAME|$OPENZEV_DB_SECRETS_DIR|$*" >> calls\n')
    fake.chmod(0o700)
    env = {**os.environ, "COMPOSE_CMD": str(fake), "COMPOSE_PROJECT_NAME": "other",
           "OPENZEV_DB_SECRETS_DIR": ".db-secrets"}
    folder = tmp_path / ".db-secrets-demo"

    # A failed key generation must not publish an incomplete secret directory.
    openssl = tmp_path / "openssl"
    openssl.write_text("#!/bin/sh\nexit 1\n")
    openssl.chmod(0o700)
    failed = subprocess.run(["sh", script], env={**env, "PATH": f"{tmp_path}:{env['PATH']}"}, timeout=10)
    assert failed.returncode and not folder.exists()
    assert not (tmp_path / "calls").exists()

    def start():
        subprocess.run(["sh", script], check=True, env=env, timeout=10)
        assert folder.stat().st_mode & 0o777 == 0o700
        return {p.name: p.read_text() for p in folder.iterdir()}

    first = start()
    assert set(first) == {"openzev", *compose_postgres.ROLES, "compose.env"}
    assert len(set(first.values())) == 4
    project = first["compose.env"].splitlines()[0].removeprefix("COMPOSE_PROJECT_NAME=")
    assert project.startswith("openzev-demo-")
    assert "OPENZEV_DB_SECRETS_DIR=.db-secrets-demo" in first["compose.env"]
    assert start() == first
    assert not (tmp_path / ".db-secrets").exists()
    calls = (tmp_path / "calls").read_text().splitlines()
    prefix = (
        f"||-p {project} --env-file .db-secrets-demo/compose.env "
        "-f docker-compose.yml -f docker/compose.demo.yml "
    )
    assert calls == [prefix + "up -d --build --wait", prefix + "exec -T backend python manage.py seed_demo"] * 2
    (folder / "openzev_runtime").unlink()
    assert subprocess.run(["sh", script], env=env, timeout=10).returncode
    assert (tmp_path / "calls").read_text().splitlines() == calls
    folder.rename(tmp_path / "first-checkout")
    assert start()["compose.env"] != first["compose.env"]


class ComposeRecoveryTests(TestCase):
    def test_only_long_running_services_restart(self):
        for name in STACKS:
            for service, definition in load_services(name).items():
                with self.subTest(file=name, service=service):
                    expected = None if service in ("bootstrap", "migrate") else "unless-stopped"
                    self.assertEqual(definition.get("restart"), expected)

    def test_worker_can_finish_a_running_task_on_shutdown(self):
        for name in STACKS:
            with self.subTest(file=name):
                self.assertEqual(load_services(name)["worker"].get("stop_grace_period"), "5m")

    def run_probe(self, name, status):
        """Run the health check's Python source. Return its exit code and the mock connection."""
        command = load_services(name)[STACKS[name][0]]["healthcheck"]["test"]
        self.assertEqual(command[:3], ["CMD", "python", "-c"])
        with patch("http.client.HTTPConnection") as connect, \
                patch.dict(os.environ, ALLOWED_HOSTS="zev.example.ch,www.example.ch"), \
                self.assertRaises(SystemExit) as stop:
            connect.return_value.getresponse.return_value.status = status
            exec(command[3], {})
        return int(stop.exception.code), connect

    # The flag skips the database in some views. The probe must not use one of them.
    @patch.dict(os.environ, FEATURE_ZEV_SELF_REGISTRATION_ENABLED="false")
    @override_settings(
        DEBUG=False, ALLOWED_HOSTS=["zev.example.ch"], SECURE_SSL_REDIRECT=True,
    )
    def test_probe_gets_a_database_backed_answer_in_production(self):
        for name, (_, port) in STACKS.items():
            with self.subTest(file=name):
                code, connect = self.run_probe(name, 200)
                self.assertEqual(code, 0)
                self.assertEqual(connect.call_args.args, ("127.0.0.1", port))
                args, kwargs = connect.return_value.request.call_args
                if port == 8080:
                    # The bundled nginx appends the loopback probe's actual peer.
                    kwargs["headers"]["X-Forwarded-For"] += ", 127.0.0.1"
                with trusted_proxies(2, "127.0.0.1"), self.assertNumQueries(1):
                    response = self.client_class().generic(*args, **kwargs)
                self.assertEqual(response.status_code, 200)

    def test_probe_fails_on_any_other_answer(self):
        for name in STACKS:
            for status in (301, 400, 404, 500, 502):
                with self.subTest(file=name, status=status):
                    self.assertEqual(self.run_probe(name, status)[0], 1)
