"""Production Compose stacks must recover from a crash, a Docker restart or a reboot.

Docker skips ``on-failure`` containers after a daemon restart, and it never
restarts a container because it is unhealthy. The policy and the start script
bring the stack back. The health check only reports whether requests are served.
"""

import os
from pathlib import Path
from unittest.mock import patch

import yaml
from django.test import TestCase, override_settings
from testing.helpers import trusted_proxies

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


class ComposeRecoveryTests(TestCase):
    def test_every_service_restarts_unless_the_operator_stopped_it(self):
        for name in STACKS:
            for service, definition in load_services(name).items():
                with self.subTest(file=name, service=service):
                    self.assertEqual(definition.get("restart"), "unless-stopped")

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
