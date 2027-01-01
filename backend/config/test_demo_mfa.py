"""Run the launcher against a disposable config with Compose replaced by a no-op."""

import os
import shutil
import subprocess
from pathlib import Path

import yaml
from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[2]


def test_demo_sets_a_private_stable_key_and_uses_the_nginx_origin(tmp_path):
    (tmp_path / "backend").mkdir()
    (tmp_path / "scripts").mkdir()
    launcher = tmp_path / "scripts/start-demo-environment.sh"
    shutil.copy(ROOT / "scripts/start-demo-environment.sh", launcher)
    shutil.copy(ROOT / "backend/.env.example", tmp_path / "backend/.env.example")

    def launch():
        return subprocess.run(
            ["sh", str(launcher)], env={**os.environ, "COMPOSE_CMD": ":"}, check=True,
            capture_output=True, text=True, timeout=10,
        )

    result = launch()
    env = tmp_path / "backend/.env"
    created = env.read_text()
    key, = (line.split("=", 1)[1] for line in created.splitlines() if line.startswith("MFA_ENCRYPTION_KEYS="))
    Fernet(key.encode())
    assert key not in result.stdout + result.stderr
    assert env.stat().st_mode & 0o077 == 0
    launch()
    assert env.read_text() == created
    env.write_text("DEBUG=True\n")
    launch()
    assert env.read_text() == "DEBUG=True\n"

    demo = yaml.safe_load((ROOT / "docker/compose.demo.yml").read_text())
    assert demo["services"]["backend"]["environment"]["WEBAUTHN_ORIGIN"] == "http://localhost:8080"


def test_demo_defers_privileged_mfa_on_all_django_services():
    services = yaml.safe_load((ROOT / "docker/compose.demo.yml").read_text())["services"]
    for name in ("backend", "migrate", "worker", "beat"):
        assert services[name]["environment"]["PRIVILEGED_MFA_ENFORCE_AT"] == "9999-01-01T00:00:00+00:00"


def test_development_and_production_examples_keep_immediate_enforcement():
    for name in ("backend/.env.example", "backend/.env.production.example"):
        for line in (ROOT / name).read_text().splitlines():
            key, _, value = line.partition("=")
            if key.strip() == "PRIVILEGED_MFA_ENFORCE_AT":
                assert not value.strip(), name
