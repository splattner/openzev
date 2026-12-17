"""Check chart routing, transport values, overrides, and development-default guards."""
import json
import subprocess
from pathlib import Path

import yaml

CHART = Path(__file__).resolve().parents[1] / "charts" / "openzev"
RELEASE = "security-check-openzev"
PRODUCTION = {
    "secretKey.existingSecret.name": "openzev-django-secret",
    "database.existingSecret.name": "openzev-db-secret",
    "frontendUrl": "https://openzev.example.com",
}
INLINE_PRODUCTION = {
    "secretKey.value": "real-secret-for-render-check",
    "database.url": "postgres://user:pass@db.example:5432/openzev",
    "frontendUrl": PRODUCTION["frontendUrl"],
}


def value_args(values):
    return [arg for key, value in values.items() for arg in ("--set-json", f"{key}={json.dumps(value)}")]


def render(*options):
    manifest = subprocess.check_output(
        ["helm", "template", "security-check", str(CHART), *options], text=True, timeout=30,
    )
    return [doc for doc in yaml.safe_load_all(manifest) if doc]


def resource(documents, kind, component):
    document, = [doc for doc in documents if doc["kind"] == kind and doc["metadata"]["name"] == f"{RELEASE}-{component}"]
    return document


def backend_environment(documents):
    deployment = resource(documents, "Deployment", "backend")
    backend, = [container for container in deployment["spec"]["template"]["spec"]["containers"] if container["name"] == "backend"]
    names = [entry["name"] for entry in backend["env"]]
    assert len(names) == len(set(names)), "Backend environment names must be unique."
    return {entry["name"]: entry.get("value") for entry in backend["env"]}


def check_public_routes(documents):
    ingress, = [doc for doc in documents if doc["kind"] == "Ingress"]
    paths = [path for rule in ingress["spec"]["rules"] for path in rule["http"]["paths"]]
    assert {(path["path"], path["pathType"], path["backend"]["service"]["name"]) for path in paths} == {
        ("/", "Prefix", f"{RELEASE}-frontend"),
        ("/api", "Prefix", f"{RELEASE}-backend"),
    }, "Public /admin routes must use the frontend; only /api belongs to the backend."
    assert resource(documents, "Service", "backend")["spec"]["type"] == "ClusterIP"
    frontend = resource(documents, "Service", "frontend")
    assert frontend["spec"]["ports"][0]["port"] == 80
    assert frontend["spec"]["ports"][0]["targetPort"] == "http"
    pod = resource(documents, "Deployment", "frontend")["spec"]["template"]["spec"]
    assert pod["containers"][0]["ports"][0]["containerPort"] == 8080


def reject(options, expected):
    result = subprocess.run(
        ["helm", "template", "security-check", str(CHART), *options],
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode != 0, f"Expected render failure for {expected}"
    slash = expected.replace(".", "/")
    assert expected in result.stderr or slash in result.stderr, result.stderr


def check_metrics():
    disabled = render(*value_args(PRODUCTION))
    assert all(not doc["metadata"]["name"].endswith("-metrics") for doc in disabled)
    for key in ("METRICS_ENABLED", "METRICS_PORT", "METRICS_PATH"):
        reject(value_args({**PRODUCTION, f"backend.extraEnv.{key}": "true"}), f"backend.extraEnv.{key}")
    enabled = {**PRODUCTION, "metrics.enabled": True}
    reject(value_args(enabled), "metrics.networkPolicy.enabled")
    reject(value_args({**PRODUCTION, "metrics.extraEnv.METRICS_ENABLED": "true"}), "metrics.extraEnv")
    for key in ("worker.extraEnv.CELERY_BROKER_URL", "backend.extraEnv.DATABASE_URL", "beat.extraEnv.CELERY_BROKER_URL"):
        reject(value_args({**enabled, "metrics.networkPolicy.enabled": True, key: "override"}), key)
    for key, value in (
        ("enabled", "false"), ("port", 8000), ("port", 8080), ("port", 65536),
        ("extraEnv.LOG_LEVEL", "trace"),
        ("portName", "123"), ("path", "/?token=bad"), ("networkPolicy.monitoringNamespace", ""),
    ):
        reject(value_args({**PRODUCTION, f"metrics.{key}": value}), f"metrics.{key}")

    default = render(*value_args({**enabled, "metrics.networkPolicy.enabled": False}))
    check_public_routes(default)
    assert [d for d in default if d["kind"] in ("ServiceMonitor", "NetworkPolicy")] == []
    service = resource(default, "Service", "metrics")["spec"]
    assert service["ports"] == [{"name": "metrics", "port": 9100, "targetPort": "metrics", "protocol": "TCP"}]
    for component in ("backend", "worker", "beat", "frontend"):
        assert resource(default, "Deployment", component) == resource(disabled, "Deployment", component)

    policy_only = render(*value_args({**enabled, "metrics.networkPolicy.enabled": True}))
    assert resource(policy_only, "NetworkPolicy", "metrics")["spec"]["ingress"][0]["from"] == [
        {"namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": "monitoring"}}},
    ]
    placement = {
        "nodeSelector": {"workload": "ops"},
        "tolerations": [{"key": "dedicated", "value": "ops", "effect": "NoSchedule"}],
        "affinity": {"podAntiAffinity": {"preferredDuringSchedulingIgnoredDuringExecution": []}},
    }
    documents = render(*value_args({
        **enabled, "metrics.port": 9123, "metrics.portName": "scrape",
        "metrics.path": "/ops/scrape", "metrics.networkPolicy.enabled": True,
        "metrics.networkPolicy.monitoringNamespace": "observability", "metrics.networkPolicy.podLabels": {"app": "prometheus"},
        "metrics.extraEnv": {"LOG_LEVEL": "WARNING", "LOG_FORMAT": "plain"},
        **{f"metrics.{key}": value for key, value in placement.items()},
        "metrics.serviceMonitor.enabled": True, "metrics.serviceMonitor.interval": "45s",
        "metrics.serviceMonitor.labels": {"release": "ops"}, "backend.replicaCount": 3,
        "backend.service.type": "LoadBalancer", "backend.image.tag": "test-tag",
        "worker.extraEnv.EXPORT_RUNNER_TIMEOUT_S": "600", "redis.url": "redis://queue:6379/5",
    }))
    deployment = resource(documents, "Deployment", "metrics")["spec"]
    assert deployment["replicas"] == 1 and deployment["strategy"]["type"] == "Recreate"
    pod = deployment["template"]
    assert all(pod["spec"][key] == value for key, value in placement.items())
    container, = pod["spec"]["containers"]
    assert container["image"].endswith(":test-tag")
    assert container["command"] == ["python", "manage.py", "run_metrics_server"]
    assert container["securityContext"]["capabilities"]["drop"] == ["ALL"]
    assert container["resources"]["limits"]["memory"] == "512Mi"
    assert container["ports"] == [{"name": "scrape", "containerPort": 9123, "protocol": "TCP"}]
    for probe in ("readinessProbe", "livenessProbe"):
        assert container[probe] == {"tcpSocket": {"port": "scrape"}}
    env = {entry["name"]: entry for entry in container["env"]}
    for key, expected in (
        ("METRICS_ENABLED", "true"), ("METRICS_PORT", "9123"), ("METRICS_PATH", "/ops/scrape"),
        ("LOG_LEVEL", "WARNING"), ("LOG_FORMAT", "plain"),
        ("EXPORT_RUNNER_TIMEOUT_S", "600"), ("CELERY_BROKER_URL", "redis://queue:6379/5"),
    ):
        assert env[key]["value"] == expected
    assert env["DATABASE_URL"]["valueFrom"]["secretKeyRef"]["name"] == PRODUCTION["database.existingSecret.name"]
    assert "EMAIL_HOST_PASSWORD" not in env and "volumeMounts" not in container

    service = resource(documents, "Service", "metrics")
    assert service["spec"]["type"] == "ClusterIP"
    assert service["spec"]["ports"] == [{"name": "scrape", "port": 9123, "targetPort": "scrape", "protocol": "TCP"}]
    selector = service["spec"]["selector"]
    assert selector == {"app.kubernetes.io/instance": "security-check", "app.kubernetes.io/component": "metrics"}
    assert selector.items() <= pod["metadata"]["labels"].items()
    assert selector.items() <= service["metadata"]["labels"].items()
    monitor = resource(documents, "ServiceMonitor", "metrics")
    assert monitor["metadata"]["labels"]["release"] == "ops"
    assert monitor["spec"]["selector"]["matchLabels"] == selector
    assert monitor["spec"]["endpoints"] == [{"port": "scrape", "path": "/ops/scrape", "interval": "45s"}]
    policy = resource(documents, "NetworkPolicy", "metrics")["spec"]
    assert policy["podSelector"]["matchLabels"] == selector
    assert policy["policyTypes"] == ["Ingress"]
    assert policy["ingress"] == [{
        "from": [{
            "namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": "observability"}},
            "podSelector": {"matchLabels": {"app": "prometheus"}},
        }],
        "ports": [{"protocol": "TCP", "port": "scrape"}],
    }]
    assert [doc for doc in documents if doc["kind"] == "Ingress"] == [d for d in disabled if d["kind"] == "Ingress"]
    assert [p["name"] for p in resource(documents, "Service", "backend")["spec"]["ports"]] == ["http"]


def main():
    check_metrics()
    for key in INLINE_PRODUCTION:
        other_values = {name: value for name, value in INLINE_PRODUCTION.items() if name != key}
        reject(value_args(other_values), key)
        for empty_value in ("", " "):
            reject(value_args({**INLINE_PRODUCTION, key: empty_value}), key)
    for key in ("debug", "backend.secureSslRedirect"):
        reject(["--set-string", f"{key}=false"], key)
    for key in ("backend.numProxies", "backend.hstsSeconds"):
        reject(value_args({key: -1}), key)
    for key in ("DEBUG", "NUM_PROXIES", "SECURE_SSL_REDIRECT", "SECURE_HSTS_SECONDS"):
        reject(value_args({"debug": True, f"backend.extraEnv.{key}": "false"}), f"backend.extraEnv.{key}")

    for debug, proxies, redirect, hsts in (
        (True, 0, False, 0), (True, 0, True, 31536000),
        (False, 0, True, 31536000), (False, 1, True, 31536000),
        (False, 1, False, 0), (False, 2, True, 1234),
    ):
        documents = render(*value_args({
            **PRODUCTION, "debug": debug, "backend.numProxies": proxies,
            "backend.secureSslRedirect": redirect, "backend.hstsSeconds": hsts,
            "backend.extraEnv.OAUTH_ALLOW_PRIVATE_HOSTS": "True",
            "backend.extraEnv.DJANGO_ADMIN_ENABLED": "True",
        }))
        check_public_routes(documents)
        environment = backend_environment(documents)
        assert environment["DEBUG"] == str(debug).lower()
        assert environment["NUM_PROXIES"] == str(proxies)
        assert environment["SECURE_SSL_REDIRECT"] == str(redirect).lower()
        assert environment["SECURE_HSTS_SECONDS"] == str(hsts)
        assert environment["OAUTH_ALLOW_PRIVATE_HOSTS"] == "True"
        assert environment["DJANGO_ADMIN_ENABLED"] == "True"

    documents = render(*value_args(PRODUCTION))
    for component in ("backend", "worker", "beat", "frontend"):
        pod = resource(documents, "Deployment", component)["spec"]["template"]["spec"]
        assert pod["securityContext"]["runAsUser"] == 10001
        assert pod["containers"][0]["securityContext"]["capabilities"]["drop"] == ["ALL"]

    documents = render(*value_args({
        **PRODUCTION, "backend.securityContext.readOnlyRootFilesystem": True,
        "backend.resources": {},
    }))
    pod = resource(documents, "Deployment", "backend")["spec"]["template"]["spec"]
    assert pod["containers"][0]["securityContext"]["readOnlyRootFilesystem"] is True
    assert pod["containers"][0]["securityContext"]["allowPrivilegeEscalation"] is False
    assert pod["containers"][0]["resources"]["limits"]["memory"] == "1Gi"
    removals = {f"{component}.{key}": None for component in ("backend", "worker", "beat", "frontend")
                for key in ("podSecurityContext", "securityContext", "resources")}
    documents = render(*value_args({**PRODUCTION, **removals}))
    for component in ("backend", "worker", "beat", "frontend"):
        pod = resource(documents, "Deployment", component)["spec"]["template"]["spec"]
        assert "securityContext" not in pod
        assert "securityContext" not in pod["containers"][0]
        assert "resources" not in pod["containers"][0]
    print("Helm routing, private metrics, transport, guard, and override checks passed.")


if __name__ == "__main__":
    main()
