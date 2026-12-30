"""Run Django's production checks on the settings implied by the Helm example.

CI separately renders the chart. A system check failure during migration
would prevent the backend container from starting.
"""

import re
from pathlib import Path

import yaml
from django.core.management import call_command
from django.test import SimpleTestCase, override_settings

from config.client_ip import trusted_proxy_networks

README = Path(__file__).resolve().parents[2] / "charts" / "openzev" / "README.md"

# Development defaults the settings module falls back to when the chart omits
# the corresponding environment variable (see config/settings.py and the
# conditional env entries the chart renders for the backend deployment).
_DEV_ALLOWED_HOSTS = ["localhost", "127.0.0.1"]
_DEV_CORS_ORIGINS = ["http://localhost:5173", "http://localhost:3000"]
_DEV_FRONTEND_URL = "http://localhost:5173"
_DEV_RP_ID = "localhost"
_CONSOLE_EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"


def _example_values() -> dict:
    """Return the parsed YAML block under the README's "## Example values"."""
    text = README.read_text(encoding="utf-8")
    if "## Example values" not in text:
        raise AssertionError(f"README section '## Example values' not found in {README}")
    section = text.split("## Example values", 1)[1]
    match = re.search(r"```yaml\n(.*?)```", section, re.S)
    if match is None:
        raise AssertionError(f"no yaml example block under '## Example values' in {README}")
    values = yaml.safe_load(match.group(1))
    if not isinstance(values, dict):
        raise AssertionError(f"example values block in {README} is not a YAML mapping")
    return values


def _split(raw) -> list[str]:
    """Split a comma-separated values entry like Django's env.list()."""
    return [item.strip() for item in str(raw).split(",") if item.strip()]


def _effective_settings(values: dict) -> dict:
    """Map example values to the settings the backend template would produce.

    Mirrors `charts/openzev/templates/backend-deployment.yaml` and the shared
    environment in `_helpers.tpl`: unconditional env entries use the example
    value, conditional ones fall back to the development defaults from
    `config/settings.py` when absent or empty.
    """
    backend = values.get("backend") or {}
    webauthn = values.get("webauthn") or {}
    email = values.get("email") or {}
    cors_origins = _split(backend.get("corsAllowedOrigins") or "")
    # backend-deployment.yaml: csrfTrustedOrigins falls back to
    # corsAllowedOrigins, and settings.py falls back to CORS_ALLOWED_ORIGINS.
    csrf_origins = _split(backend.get("csrfTrustedOrigins") or "") or cors_origins
    return {
        "FRONTEND_URL": str(values.get("frontendUrl") or _DEV_FRONTEND_URL),
        "ALLOWED_HOSTS": _split(backend.get("allowedHosts") or "") or _DEV_ALLOWED_HOSTS,
        "CORS_ALLOWED_ORIGINS": cors_origins or _DEV_CORS_ORIGINS,
        "CSRF_TRUSTED_ORIGINS": csrf_origins or _DEV_CORS_ORIGINS,
        "WEBAUTHN_RP_ID": str(webauthn.get("rpId") or _DEV_RP_ID),
        "WEBAUTHN_ORIGIN": str(webauthn.get("origin") or _DEV_FRONTEND_URL),
        "EMAIL_BACKEND": str(email.get("backend") or _CONSOLE_EMAIL_BACKEND),
        "EMAIL_HOST": str(email.get("host") or "localhost"),
        "DEFAULT_FROM_EMAIL": str(email.get("defaultFromEmail") or "openzev@example.com"),
    }


class HelmExampleValuesTests(SimpleTestCase):
    def test_production_install_creates_the_namespace_before_secrets(self):
        section = README.read_text(encoding="utf-8").split("## Use as a Helm repo", 1)[1].split("\n## ", 1)[0]
        commands = [
            " ".join(line.split())
            for block in re.findall(r"```bash\n(.*?)```", section, re.S)
            for line in block.replace("\\\n", " ").splitlines()
            if line.lstrip().startswith(("kubectl ", "helm install ", "helm upgrade "))
        ]
        database = _example_values()["database"]["existingSecret"]
        self.assertEqual(
            commands,
            [
                "kubectl create namespace openzev",
                f"kubectl -n openzev create secret generic {database['name']} --from-file={database['key']}",
                "helm upgrade --install openzev openzev/openzev -n openzev --wait -f values-prod.yaml",
            ],
        )

    def test_example_passes_production_system_checks(self):
        """The documented example must satisfy every DEBUG=False check.

        `call_command("check")` raises SystemCheckError naming the failed
        check IDs, so a regression here fails with the offending setting.
        """
        with override_settings(DEBUG=False, **_effective_settings(_example_values())):
            call_command("check")

    def test_example_references_separate_signing_secrets(self):
        values = _example_values()
        django = values["secretKey"]["existingSecret"]
        jwt = values["jwtSigningKey"]["existingSecret"]
        self.assertTrue(django["name"] and jwt["name"])
        self.assertEqual(django["key"], "SECRET_KEY")
        self.assertEqual(jwt["key"], "JWT_SIGNING_KEY")

    def test_example_enables_trusted_https_transport(self):
        backend = _example_values().get("backend") or {}
        self.assertEqual(backend.get("numProxies"), 1)
        self.assertTrue(trusted_proxy_networks(",".join(backend["trustedProxyCidrs"]), backend["numProxies"]))
        self.assertIs(backend.get("secureSslRedirect"), True)
        self.assertEqual(backend.get("hstsSeconds"), 0)  # The ingress owns HSTS.
