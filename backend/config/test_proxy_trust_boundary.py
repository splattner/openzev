"""Pin the proxy trust boundary across delivery modes.

Production Compose retains the edge address as well as the client. Only
the operator can specify the actual trusted proxy addresses.
"""

import json
import re
from pathlib import Path
from urllib.parse import urlsplit

import yaml
from django.test import SimpleTestCase

from config.client_ip import trusted_proxy_networks

REPO_ROOT = Path(__file__).resolve().parents[2]


def read(name):
    return (REPO_ROOT / name).read_text(encoding="utf-8")


def load_yaml(name):
    return yaml.safe_load(read(name))


class ProxyTrustBoundaryTests(SimpleTestCase):
    def test_production_compose_ports_are_loopback_only(self):
        standard = load_yaml("docker-compose.yml")
        fullstack = load_yaml("docker-compose.fullstack.yml")

        self.assertEqual(standard["services"]["frontend"]["ports"], ["127.0.0.1:8080:8080"])
        self.assertEqual(fullstack["services"]["app"]["ports"], ["127.0.0.1:8080:8080"])
        self.assertNotIn("ports", standard["services"]["backend"])

    def test_production_compose_keeps_both_trusted_hops(self):
        standard = load_yaml("docker-compose.yml")
        fullstack = load_yaml("docker-compose.fullstack.yml")

        self.assertEqual(standard["services"]["backend"]["environment"]["NUM_PROXIES"], 2)
        self.assertEqual(fullstack["services"]["app"]["environment"]["NUM_PROXIES"], 2)
        self.assertIn("TRUSTED_PROXY_CIDRS=\n", read("backend/.env.production.example"))

    def test_fullstack_does_not_override_operator_cors(self):
        fullstack = load_yaml("docker-compose.fullstack.yml")

        self.assertNotIn("CORS_ALLOWED_ORIGINS", fullstack["services"]["app"]["environment"])

    def test_nginx_configs_append_their_peer_and_filter_scheme(self):
        for name in ("frontend/nginx.compose.conf", "docker/fullstack-nginx.conf"):
            nginx = read(name)
            with self.subTest(config=name):
                self.assertIn("proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;", nginx)
                self.assertIn("proxy_set_header X-Forwarded-Proto $forwarded_scheme;", nginx)
                self.assertIn('proxy_set_header X-Real-IP "";', nginx)
                self.assertIn('proxy_set_header Forwarded "";', nginx)
                scheme = re.search(r"map\s+\$http_x_forwarded_proto\s+\$forwarded_scheme\s*\{([^}]*)\}", nginx)
                self.assertIsNotNone(scheme)
                entries = [entry.split() for entry in scheme.group(1).split(";") if entry.strip()]
                self.assertCountEqual(entries, [["http", "http"], ["https", "https"], ["default", '""']])

    def test_dev_compose_keeps_zero_trusted_hops(self):
        compose = load_yaml("docker-compose.dev.yml")

        self.assertEqual(compose["services"]["backend"]["environment"]["NUM_PROXIES"], 0)
        self.assertIn("8001:8000", compose["services"]["backend"]["ports"])

    def test_dev_compose_publishes_postgres_and_valkey_only_on_loopback(self):
        services = load_yaml("docker-compose.dev.yml")["services"]

        self.assertEqual(services["db"]["ports"], ["127.0.0.1:5432:5432"])
        self.assertEqual(services["valkey"]["ports"], ["127.0.0.1:6379:6379"])

    def test_dev_clients_use_compose_service_addresses(self):
        services = load_yaml("docker-compose.dev.yml")["services"]
        addresses = {
            "DATABASE_URL": ("db", 5432),
            "CELERY_BROKER_URL": ("valkey", 6379),
            "CACHE_URL": ("valkey", 6379),
        }

        for name in ("backend", "worker", "beat"):
            for key, address in addresses.items():
                with self.subTest(service=name, variable=key):
                    url = urlsplit(services[name]["environment"][key])
                    self.assertEqual((url.hostname, url.port), address)

    def test_demo_launcher_disables_the_production_proxy_requirement(self):
        script = read("scripts/start-demo-environment.sh")
        self.assertIn("-f docker-compose.yml -f docker/compose.demo.yml", script.split(" up -d")[0])
        override = load_yaml("docker/compose.demo.yml")["services"]
        for service in ("backend", "worker", "beat"):
            with self.subTest(service=service):
                env = override[service]["environment"]
                self.assertEqual(env["NUM_PROXIES"], 0)
                self.assertEqual(trusted_proxy_networks(env["TRUSTED_PROXY_CIDRS"], env["NUM_PROXIES"]), ())

    def test_release_compose_matches_fullstack_trust_boundary(self):
        services = load_yaml("deploy/docker-compose.yml")["services"]
        self.assertEqual(services["app"]["ports"], ["127.0.0.1:8080:8080"])
        self.assertEqual(services["app"]["environment"]["NUM_PROXIES"], 2)
        for name, service in services.items():
            if name != "app":
                self.assertNotIn("ports", service)

    def test_helm_defaults_safe_and_worker_has_no_num_proxies(self):
        values = load_yaml("charts/openzev/values.yaml")
        worker = read("charts/openzev/templates/worker-deployment.yaml")
        backend = read("charts/openzev/templates/backend-deployment.yaml")

        self.assertEqual(values["backend"]["numProxies"], 0)
        self.assertEqual(values["backend"]["trustedProxyCidrs"], [])
        self.assertNotIn("NUM_PROXIES", worker)
        self.assertNotIn("NUM_PROXIES", read("charts/openzev/templates/_helpers.tpl"))
        self.assertIn("NUM_PROXIES", backend)

    def test_helm_schema_rejects_invalid_num_proxies(self):
        schema = json.loads(read("charts/openzev/values.schema.json"))
        num_proxies = schema["properties"]["backend"]["properties"]["numProxies"]
        self.assertEqual(num_proxies.get("type"), "integer")
        self.assertEqual(num_proxies.get("minimum"), 0)
