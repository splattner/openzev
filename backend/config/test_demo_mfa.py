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

    demo = yaml.safe_load((ROOT / "scripts/demo-origin.yml").read_text())
    assert demo["services"]["backend"]["environment"]["WEBAUTHN_ORIGIN"] == "http://localhost:8080"
