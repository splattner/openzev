"""Check chart routing, transport values, overrides, and development-default guards."""
import json
import re
import secrets
import subprocess
from pathlib import Path

import yaml

CHART = Path(__file__).resolve().parents[1] / "charts" / "openzev"
RELEASE = "security-check"
FULLNAME = f"{RELEASE}-openzev"
PRODUCTION = {
    "secretKey.existingSecret.name": "openzev-django-secret",
    "jwtSigningKey.existingSecret.name": "openzev-jwt-secret",
    "database.existingSecret.name": "openzev-db-secret",
    "frontendUrl": "https://openzev.example.com",
}
INLINE_PRODUCTION = {
    "secretKey.value": secrets.token_hex(32),
    "jwtSigningKey.value": secrets.token_urlsafe(32),
    "database.url": "postgres://user:pass@db.example:5432/openzev",
    "frontendUrl": PRODUCTION["frontendUrl"],
}


def value_args(values):
    return [arg for key, value in values.items() for arg in ("--set-json", f"{key}={json.dumps(value)}")]


def render(*options):
    manifest = subprocess.check_output(
        ["helm", "template", RELEASE, str(CHART), *options], text=True, timeout=30,
    )
    return [doc for doc in yaml.safe_load_all(manifest) if doc]


def resource(documents, kind, component):
    document, = [doc for doc in documents if doc["kind"] == kind and doc["metadata"]["name"] == f"{FULLNAME}-{component}"]
    return document


def env_entries(documents, component):
    deployment = resource(documents, "Deployment", component)
    container, = [entry for entry in deployment["spec"]["template"]["spec"]["containers"] if entry["name"] == component]
    names = [entry["name"] for entry in container["env"]]
    assert len(names) == len(set(names)), f"The {component} environment names must be unique."
    return {entry["name"]: entry for entry in container["env"]}


def environment(documents, component):
    return {name: entry.get("value") for name, entry in env_entries(documents, component).items()}


def check_public_routes(documents):
    ingress, = [doc for doc in documents if doc["kind"] == "Ingress"]
    paths = [path for rule in ingress["spec"]["rules"] for path in rule["http"]["paths"]]
    assert {(path["path"], path["pathType"], path["backend"]["service"]["name"]) for path in paths} == {
        ("/", "Prefix", f"{FULLNAME}-frontend"),
        ("/api", "Prefix", f"{FULLNAME}-backend"),
    }, "Public /admin routes must use the frontend; only /api belongs to the backend."
    assert resource(documents, "Service", "backend")["spec"]["type"] == "ClusterIP"
    frontend = resource(documents, "Service", "frontend")
    assert frontend["spec"]["ports"][0]["port"] == 80
    assert frontend["spec"]["ports"][0]["targetPort"] == "http"
    pod = resource(documents, "Deployment", "frontend")["spec"]["template"]["spec"]
    assert pod["containers"][0]["ports"][0]["containerPort"] == 8080


def reject(options, expected):
    result = subprocess.run(
        ["helm", "template", RELEASE, str(CHART), *options],
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode != 0, f"Expected render failure for {expected}"
    slash = expected.replace(".", "/")
    assert expected in result.stderr or slash in result.stderr, result.stderr


def check_signing_keys():
    keys = {"SECRET_KEY": "secretKey", "JWT_SIGNING_KEY": "jwtSigningKey"}
    for production in (PRODUCTION, INLINE_PRODUCTION):
        documents = render(*value_args({
            **production, "metrics.enabled": True, "metrics.networkPolicy.enabled": True,
        }))
        for component in ("backend", "worker", "beat", "metrics"):
            deployment = resource(documents, "Deployment", component)
            labels = deployment["metadata"]["labels"]
            assert labels["app.kubernetes.io/instance"] == RELEASE
            assert labels["app.kubernetes.io/component"] == component
            pod = deployment["spec"]["template"]["spec"]
            env = {entry["name"]: entry for entry in pod["containers"][0]["env"]}
            assert env["FRONTEND_URL"]["value"] == production["frontendUrl"]
            for name, field in keys.items():
                if production is PRODUCTION:
                    assert env[name]["valueFrom"]["secretKeyRef"] == {
                        "name": production[f"{field}.existingSecret.name"], "key": name,
                    }
                else:
                    assert env[name]["value"] == production[f"{field}.value"]
    for override in ("backend.extraEnv.SECRET_KEY", "worker.extraEnv.JWT_SIGNING_KEY", "beat.extraEnv.FRONTEND_URL"):
        reject(value_args({**PRODUCTION, override: "override"}), override)
    reject(value_args({**INLINE_PRODUCTION, "jwtSigningKey.value": "django-insecure-dev"}), "jwtSigningKey.value")
    reject(value_args({**PRODUCTION, "jwtSigningKey.existingSecret.key": " "}), "jwtSigningKey.existingSecret")
    reject(value_args({**INLINE_PRODUCTION, "jwtSigningKey.value": INLINE_PRODUCTION["secretKey.value"]}), "jwtSigningKey")
    reject(value_args({
        **PRODUCTION, "jwtSigningKey.existingSecret.name": PRODUCTION["secretKey.existingSecret.name"],
        "jwtSigningKey.existingSecret.key": "SECRET_KEY",
    }), "jwtSigningKey")


def check_encryption_keys():
    """The worker shares the backup, credential and integration keys; only the backend gets the two-factor key."""
    shared = {"CREDENTIAL_ENCRYPTION_KEYS", "BACKUP_ENCRYPTION_KEYS", "INTEGRATION_ENCRYPTION_KEYS"}
    settings = {
        **PRODUCTION, "metrics.enabled": True, "metrics.networkPolicy.enabled": True,
        "mfaEncryptionKeys.value": "mfa-key", "backupEncryptionKeys.value": "backup-key",
        "credentialEncryptionKeys.existingSecret.name": "credential-secret",
        "credentialEncryptionKeys.existingSecret.key": "oauth-links",
        "integrationEncryptionKeys.existingSecret.name": "integration-secret",
    }
    documents = render(*value_args(settings))
    for component, expected in (
        ("backend", {"MFA_ENCRYPTION_KEYS", *shared}), ("worker", shared), ("beat", set()), ("metrics", set()),
    ):
        keys = {name for name in environment(documents, component) if name.endswith("_ENCRYPTION_KEYS")}
        assert keys == expected, f"{component} gets {sorted(keys)}"

    name = "CREDENTIAL_ENCRYPTION_KEYS"
    inline = render(*value_args({**PRODUCTION, "credentialEncryptionKeys.value": "sample-key"}))
    for component in ("backend", "worker"):
        assert env_entries(documents, component)[name]["valueFrom"]["secretKeyRef"] == {
            "name": "credential-secret", "key": "oauth-links",
        }
        assert environment(inline, component)[name] == "sample-key"
    for component in ("backend", "worker", "beat"):
        setting = f"{component}.extraEnv.{name}"
        reject(value_args({**PRODUCTION, setting: "override"}), setting)


def check_installation_reporting_veto():
    """The backend and the worker send, so both get the veto."""
    name = "OPENZEV_TELEMETRY_DISABLED"
    for disabled in (False, True):
        documents = render(*value_args({**PRODUCTION, "installationReporting.disabled": disabled}))
        for component in ("backend", "worker"):
            assert environment(documents, component).get(name) == ("true" if disabled else None)
    for component in ("backend", "worker", "beat"):
        setting = f"{component}.extraEnv.{name}"
        reject(value_args({**PRODUCTION, setting: "false"}), setting)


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
    assert selector == {"app.kubernetes.io/instance": RELEASE, "app.kubernetes.io/component": "metrics"}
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


def check_workload_metrics():
    settings = {
        **PRODUCTION, "metrics.enabled": True, "metrics.workloads.enabled": True,
        "metrics.networkPolicy.enabled": True, "metrics.networkPolicy.podLabels": {"app": "prometheus"},
        "metrics.serviceMonitor.enabled": True, "metrics.portName": "scrape",
        "metrics.path": "/ops/scrape", "metrics.port": 9123,
        "backend.replicaCount": 3, "worker.replicaCount": 2,
    }
    reject(value_args({**settings, "metrics.enabled": False}), "metrics.workloads.enabled")
    reject(value_args(settings), "metrics.workloads.backendIngressFrom")
    reject(value_args({**settings, "metrics.workloads.storageMiB": 1}), "metrics.workloads.storageMiB")
    reject(value_args({**settings, "metrics.portName": "http"}), "metrics.portName")
    for key in ("worker.extraEnv.PROMETHEUS_MULTIPROC_DIR", "beat.extraEnv.METRICS_WORKLOADS_ENABLED"):
        reject(value_args({**settings, key: "override"}), key)
    peers = [{"namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": "ingress"}}}]
    documents = render(*value_args({**settings, "metrics.workloads.backendIngressFrom": peers}))
    check_public_routes(documents)
    check_workload_discovery(documents, peers)
    check_workload_pods(documents)

    external = render(*value_args({
        **settings, "metrics.networkPolicy.enabled": False, "beat.enabled": False,
        "metrics.workloads.storageMiB": 32, "metrics.workloads.resources.requests.memory": "80Mi",
        "worker.command": ["custom-launcher", "worker"],
    }))
    assert not any(doc["kind"] == "NetworkPolicy" for doc in external)
    assert not any(doc["metadata"]["name"].endswith("-beat") for doc in external)
    pod = resource(external, "Deployment", "worker")["spec"]["template"]["spec"]
    writer, reader = pod["containers"]
    assert writer["command"] == ["/start-web.sh", "--workload"]
    assert writer["args"] == ["custom-launcher", "worker"]
    assert reader["resources"]["requests"]["memory"] == "80Mi"
    assert any(v.get("emptyDir", {}).get("sizeLimit") == "32Mi" for v in pod["volumes"])

    for length in (45, 46, 54):
        override = "a" * length
        long = render(*value_args({**settings, "metrics.workloads.backendIngressFrom": peers, "fullnameOverride": override}))
        service, = [d for d in long if d["kind"] == "Service" and d["spec"].get("clusterIP") == "None"]
        name = service["metadata"]["name"]
        assert len(name) <= 63 and re.fullmatch(r"[a-z][-a-z0-9]*-metrics-workloads", name), name
        assert {d["kind"] for d in long if d["metadata"]["name"] == name} == {"Service", "ServiceMonitor", "NetworkPolicy"}


def check_workload_discovery(documents, peers):
    name = "metrics-workloads"
    service = resource(documents, "Service", name)
    selector = service["spec"]["selector"]
    assert service["spec"]["clusterIP"] == "None"
    assert service["spec"]["ports"] == resource(documents, "Service", "metrics")["spec"]["ports"]
    monitor = resource(documents, "ServiceMonitor", name)["spec"]
    assert monitor["podTargetLabels"] == ["app.kubernetes.io/component"]
    assert monitor["selector"]["matchLabels"] == selector
    assert selector.items() <= service["metadata"]["labels"].items()
    assert monitor["endpoints"] == resource(documents, "ServiceMonitor", "metrics")["spec"]["endpoints"]
    policy = resource(documents, "NetworkPolicy", name)["spec"]
    assert policy["podSelector"]["matchLabels"] == selector
    assert policy["ingress"] == resource(documents, "NetworkPolicy", "metrics")["spec"]["ingress"]
    http = resource(documents, "NetworkPolicy", "backend-http")["spec"]
    assert http["podSelector"]["matchLabels"] == {**selector, "app.kubernetes.io/component": "backend"}
    assert http["ingress"] == [{"from": peers, "ports": [{"protocol": "TCP", "port": "http"}]}]


def check_workload_pods(documents):
    selector = resource(documents, "Service", "metrics-workloads")["spec"]["selector"]
    for component in ("backend", "worker", "beat", "metrics", "frontend"):
        pod = resource(documents, "Deployment", component)["spec"]["template"]
        selected = selector.items() <= pod["metadata"]["labels"].items()
        assert selected == (component in ("backend", "worker", "beat"))
        if not selected:
            assert len(pod["spec"]["containers"]) == 1
            continue
        writer, reader = pod["spec"]["containers"]
        assert {"name": "workload-metrics", "emptyDir": {"medium": "Memory", "sizeLimit": "64Mi"}} in pod["spec"]["volumes"]
        mount = {"name": "workload-metrics", "mountPath": "/run/openzev-metrics"}
        assert mount in writer["volumeMounts"]
        assert reader["volumeMounts"] == [{**mount, "readOnly": True}]
        assert reader["command"] == ["python", "-m", "metrics_http"]
        assert reader["resources"]["requests"]["memory"] == "64Mi"
        assert reader["ports"] == [{"name": "scrape", "containerPort": 9123, "protocol": "TCP"}]
        directory = {"name": "PROMETHEUS_MULTIPROC_DIR", "value": mount["mountPath"]}
        assert directory in writer["env"]
        assert all(not e["name"].startswith("METRICS_") for e in writer["env"])
        assert {e["name"]: e["value"] for e in reader["env"]} == {
            directory["name"]: directory["value"], "METRICS_ENABLED": "true", "DEBUG": "false",
            "METRICS_PORT": "9123", "METRICS_PATH": "/ops/scrape",
        }
        if component != "backend":
            assert writer["command"] == ["/start-web.sh", "--workload"]
            assert writer["args"] == ["celery", "-A", "config", "--quiet", component]


def check_sdat_mounts():
    documents = render(*value_args({
        **PRODUCTION, "worker.sdat.credentialsSecret": "pickup-keys", "worker.sdat.gatewayClaim": "incoming",
    }))
    for component in ("backend", "beat", "worker", "frontend"):
        pod = resource(documents, "Deployment", component)["spec"]["template"]["spec"]
        mounts = [m for c in pod["containers"] for m in c.get("volumeMounts", []) if m["name"].startswith("sdat-")]
        if component != "worker":
            assert not mounts
            continue
        assert {m["mountPath"] for m in mounts} == {"/run/sdat/credentials", "/run/sdat/gateway"}
        assert all(m["readOnly"] for m in mounts)
        volumes = {v["name"]: v for v in pod["volumes"]}
        assert volumes["sdat-credentials"]["secret"] == {"secretName": "pickup-keys", "defaultMode": 0o440}
        assert volumes["sdat-gateway"]["persistentVolumeClaim"] == {"claimName": "incoming", "readOnly": True}


def main():
    check_signing_keys()
    check_sdat_mounts()
    check_metrics()
    check_workload_metrics()
    check_encryption_keys()
    check_installation_reporting_veto()
    for key in INLINE_PRODUCTION:
        other_values = {name: value for name, value in INLINE_PRODUCTION.items() if name != key}
        reject(value_args(other_values), key)
        for empty_value in ("", " "):
            reject(value_args({**INLINE_PRODUCTION, key: empty_value}), key)
    for key in ("debug", "backend.secureSslRedirect"):
        reject(["--set-string", f"{key}=false"], key)
    for key in ("backend.numProxies", "backend.hstsSeconds"):
        reject(value_args({key: -1}), key)
    # Removing the new default simulates a pre-upgrade release with --reuse-values.
    legacy = render(*value_args({**PRODUCTION, "backend.trustedProxyCidrs": None}))
    assert environment(legacy, "backend")["TRUSTED_PROXY_CIDRS"] == ""
    for cidrs in (None, [], "192.0.2.10", [""], ["192.0.2.1,192.0.2.2"], ["0.0.0.0/0"], ["::/0"], ["::/129"]):
        reject(value_args({"debug": True, "backend.numProxies": 1, "backend.trustedProxyCidrs": cidrs}),
               "backend.trustedProxyCidrs")
    for key in ("DEBUG", "NUM_PROXIES", "TRUSTED_PROXY_CIDRS", "SECURE_SSL_REDIRECT", "SECURE_HSTS_SECONDS"):
        reject(value_args({"debug": True, f"backend.extraEnv.{key}": "false"}), f"backend.extraEnv.{key}")

    for debug, proxies, redirect, hsts in (
        (True, 0, False, 0), (True, 0, True, 31536000),
        (False, 0, True, 31536000), (False, 1, True, 31536000),
        (False, 1, False, 0), (False, 2, True, 1234),
    ):
        cidrs = ["192.0.2.10", "2001:db8::/64"][:proxies]
        documents = render(*value_args({
            **PRODUCTION, "debug": debug, "backend.numProxies": proxies,
            "backend.trustedProxyCidrs": cidrs,
            "backend.secureSslRedirect": redirect, "backend.hstsSeconds": hsts,
            "backend.extraEnv.OAUTH_ALLOW_PRIVATE_HOSTS": "True",
            "backend.extraEnv.DJANGO_ADMIN_ENABLED": "True",
        }))
        check_public_routes(documents)
        backend = environment(documents, "backend")
        assert backend["DEBUG"] == str(debug).lower()
        assert backend["NUM_PROXIES"] == str(proxies)
        assert backend["TRUSTED_PROXY_CIDRS"] == ",".join(cidrs)
        for role in ("worker", "beat"):
            assert "TRUSTED_PROXY_CIDRS" not in environment(documents, role)
        assert backend["SECURE_SSL_REDIRECT"] == str(redirect).lower()
        assert backend["SECURE_HSTS_SECONDS"] == str(hsts)
        assert backend["OAUTH_ALLOW_PRIVATE_HOSTS"] == "True"
        assert backend["DJANGO_ADMIN_ENABLED"] == "True"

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
