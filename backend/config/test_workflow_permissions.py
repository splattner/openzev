"""Check the GitHub Actions trust boundaries without executing any workflow."""

import json
from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
IMAGES = {"backend", "frontend", "fullstack"}
READ = {"contents": "read"}
WRITE = {"contents": "write"}
SIGN = {"packages": "write", "id-token": "write"}
DEPLOY = {"pages": "write", "id-token": "write"}
MAIN_PUSH = "github.event_name == 'push' && github.ref == 'refs/heads/main'"
PUBLISHED = "github.event_name == 'release' && github.event.action == 'published'"
RELEASE_CALLER = (
    "github.workflow_ref == format('{0}/.github/workflows/release-please.yml@refs/heads/main', github.repository)"
)


def load(path):
    # BaseLoader resolves aliases and keeps 'on' and boolean inputs as strings.
    return yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def workflow(name):
    return load(WORKFLOWS / f"{name}.yml")


def action(job, name):
    (step,) = [s for s in job["steps"] if s.get("uses", "").startswith(name + "@")]
    return step


def test_checkouts_drop_credentials_and_pr_jobs_are_read_only():
    for path in WORKFLOWS.glob("*.y*ml"):
        config = load(path)
        for name, job in config["jobs"].items():
            for step in job.get("steps", []):
                if step.get("uses", "").startswith("actions/checkout@"):
                    assert step["with"]["persist-credentials"] == "false", (path.name, name)
            if "pull_request" in config["on"] and job.get("if") != MAIN_PUSH:
                grants = job.get("permissions", config.get("permissions"))
                assert isinstance(grants, dict) and set(grants.values()) <= {"read", "none"}, (path.name, name)


@pytest.mark.parametrize("name, permissions", [
    ("container-build", {"publish": READ | SIGN}),
    ("release-please", {
        "release-please": WRITE | {"pull-requests": "write"},
        "release-images": WRITE | SIGN,
        "release-charts": WRITE,
        "publish-site": READ | DEPLOY,
    }),
    ("release-images", {"build-push-sign": READ | SIGN, "publish-release-assets": WRITE}),
    ("release-charts", {"release-charts": WRITE}),
    ("publish-site", {"build": READ, "deploy": DEPLOY}),
])
def test_job_permissions(name, permissions):
    config = workflow(name)
    assert config["permissions"] == {}
    assert {key: job["permissions"] for key, job in config["jobs"].items()} == permissions
    for job in config["jobs"].values():
        assert "secrets" not in job


def test_pr_builds_have_no_publish_path():
    containers = workflow("container-build")
    assert set(containers["on"]) == {"push"}
    assert containers["on"]["push"]["branches"] == ["main"]
    publish = containers["jobs"]["publish"]
    assert publish["if"] == MAIN_PUSH

    # The only image build a pull request gets, so it must cover every
    # Dockerfile that a merge publishes.
    smoke = workflow("pr-quality")["jobs"]["production-image-smoke"]
    commands = "\n".join(step.get("run", "") for step in smoke["steps"])
    for item in publish["strategy"]["matrix"]["include"]:
        assert f"{item['dockerfile']} " in commands
    assert "docker push" not in commands
    for step in smoke["steps"]:
        assert not step.get("uses", "").startswith(("docker/login-action@", "sigstore/cosign-installer@"))


def test_nightly_covers_the_setups_pull_requests_skip():
    nightly = workflow("nightly")
    assert set(nightly["on"]) == {"schedule", "workflow_dispatch"}
    assert nightly["permissions"] == READ
    job = nightly["jobs"]["compatibility"]
    assert job["uses"] == "./.github/workflows/pr-quality.yml"
    assert json.loads(job["with"]["databases"]) == ["sqlite"]
    assert json.loads(job["with"]["node-versions"]) == ["24.15.0", "24.20.0"]

    jobs = workflow("pr-quality")["jobs"]
    assert """|| '["postgresql"]'""" in jobs["backend-check-test"]["strategy"]["matrix"]["database"]
    assert """|| '["26"]'""" in jobs["frontend-lint-build"]["strategy"]["matrix"]["node-version"]


def test_release_calls_require_a_new_release():
    controller = workflow("release-please")
    assert controller["on"] == {"push": {"branches": ["main"]}}
    jobs = controller["jobs"]
    for name in ("release-images", "release-charts", "publish-site"):
        assert jobs[name]["uses"] == f"./.github/workflows/{name}.yml"
        for called in workflow(name)["jobs"].values():
            for scope, level in called["permissions"].items():
                assert jobs[name]["permissions"][scope] in (level, "write")
    for name in ("release-images", "release-charts"):
        assert jobs[name]["needs"] == "release-please"
        assert jobs[name]["if"] == "${{ needs.release-please.outputs.release_created == 'true' }}"
    assert jobs["release-please"]["outputs"]["release_sha"] == "${{ steps.release.outputs.sha }}"
    assert jobs["release-images"]["with"] == {
        "tag_name": "${{ needs.release-please.outputs.tag_name }}",
        "release_sha": "${{ needs.release-please.outputs.release_sha }}",
    }
    assert jobs["release-charts"]["with"] == {"release_sha": "${{ needs.release-please.outputs.release_sha }}"}
    assert jobs["publish-site"]["needs"] == "release-charts"
    assert "if" not in jobs["publish-site"]  # default success() propagates a skipped release


def test_reusable_publishers_reject_pr_callers():
    for name, job in (("release-images", "build-push-sign"), ("release-charts", "release-charts")):
        config = workflow(name)
        assert set(config["on"]) == {"workflow_call", "release"}
        assert config["on"]["release"] == {"types": ["published"]}
        call = f"{MAIN_PUSH} && {RELEASE_CALLER}"
        if name == "release-images":
            call += " && inputs.tag_name != ''"
        call += " && inputs.release_sha != ''"
        assert config["jobs"][job]["if"] == f"({PUBLISHED}) || ({call})"

    site = workflow("publish-site")
    assert set(site["on"]) == {"push", "workflow_dispatch", "workflow_call"}
    assert site["jobs"]["build"]["if"] == f"github.event_name == 'workflow_dispatch' || ({MAIN_PUSH})"
    deploy = site["jobs"]["deploy"]
    assert deploy["needs"] == "build" and "if" not in deploy
    assert deploy["environment"]["name"] == "github-pages"
    chart = action(workflow("release-charts")["jobs"]["release-charts"], "helm/chart-releaser-action")
    assert chart["env"]["CR_TOKEN"] == "${{ secrets.GITHUB_TOKEN }}"
    assert chart["with"]["packages_with_index"] == "true"


def test_preview_and_release_images_are_signed_and_attested():
    for job, tags in (
        (workflow("container-build")["jobs"]["publish"],
         ["type=raw,value=main", "type=sha,prefix=main-,format=short"]),
        (workflow("release-images")["jobs"]["build-push-sign"],
         ["type=raw,value=${{ env.TAG_NAME }}", "type=raw,value=latest"]),
    ):
        assert {item["image"] for item in job["strategy"]["matrix"]["include"]} == IMAGES
        assert action(job, "docker/login-action")["with"]["password"] == "${{ secrets.GITHUB_TOKEN }}"
        assert action(job, "docker/metadata-action")["with"]["tags"].splitlines() == tags
        build = action(job, "docker/build-push-action")["with"]
        assert build["push"] == build["sbom"] == build["provenance"] == "true"
        assert build["tags"] == "${{ steps.meta.outputs.tags }}"
        metadata = next(step["run"] for step in job["steps"] if step.get("id") == "sbom")
        assert "@${{ steps.build.outputs.digest }}" in metadata
        image_ref = "${{ steps.sbom.outputs.image_ref }}"
        sign = next(step for step in job["steps"] if "cosign sign" in step.get("run", ""))
        attest = next(step for step in job["steps"] if "cosign attest" in step.get("run", ""))
        assert image_ref in sign["run"] and image_ref in attest["run"]
        assert '--predicate "$SBOM_FILE"' in attest["run"]
        trivy = action(job, "aquasecurity/trivy-action")["with"]
        artifact = action(job, "actions/upload-artifact")["with"]
        assert trivy["format"] == "spdx-json" and trivy["image-ref"] == image_ref
        assert trivy["output"] == "${{ steps.sbom.outputs.sbom_file }}"
        assert artifact["path"] == attest["env"]["SBOM_FILE"] == trivy["output"]
        assert artifact["if-no-files-found"] == "error"


def test_release_images_and_files_use_the_tagged_commit():
    images = workflow("release-images")
    inputs = images["on"]["workflow_call"]["inputs"]
    assert set(inputs) == {"tag_name", "release_sha"}
    assert all(value == {"type": "string", "required": "true"} for value in inputs.values())
    assert images["env"]["RELEASE_SHA"] == "${{ inputs.release_sha || github.sha }}"
    for job in images["jobs"].values():
        assert action(job, "actions/checkout")["with"]["ref"] == "${{ env.RELEASE_SHA }}"
    build = images["jobs"]["build-push-sign"]
    labels = action(build, "docker/metadata-action")["with"]["labels"]
    assert labels == "org.opencontainers.image.revision=${{ env.RELEASE_SHA }}"
    args = action(build, "docker/build-push-action")["with"]["build-args"].splitlines()
    assert "OCI_REVISION=${{ env.RELEASE_SHA }}" in args
    assert "OCI_VERSION=${{ env.TAG_NAME }}" in args
    assert "OPENZEV_RELEASE=true" in args
    for job in workflow("container-build")["jobs"].values():
        assert "OPENZEV_RELEASE" not in action(job, "docker/build-push-action")["with"]["build-args"]


def test_release_charts_use_the_tagged_commit():
    charts = workflow("release-charts")
    assert charts["on"]["workflow_call"]["inputs"] == {"release_sha": {"type": "string", "required": "true"}}
    checkout = action(charts["jobs"]["release-charts"], "actions/checkout")["with"]
    assert checkout["ref"] == "${{ inputs.release_sha || github.sha }}"
    assert checkout["fetch-depth"] == "0"


def test_release_assets_follow_successful_image_jobs():
    images = workflow("release-images")
    assert images["env"]["TAG_NAME"] == "${{ inputs.tag_name || github.event.release.tag_name }}"
    producer = images["jobs"]["build-push-sign"]
    metadata = next(step["run"] for step in producer["steps"] if step.get("id") == "sbom")
    assert '${TAG_NAME}.spdx.json"' in metadata and "${{ env.TAG_NAME }}" not in metadata
    assert action(producer, "actions/upload-artifact")["with"]["name"] == "sbom-${{ matrix.image }}"

    assets = images["jobs"]["publish-release-assets"]
    assert assets["needs"] == "build-push-sign" and "if" not in assets
    download = action(assets, "actions/download-artifact")["with"]
    assert download["pattern"] == "sbom-*"
    assert download["path"] == "sbom-assets"
    upload = action(assets, "softprops/action-gh-release")["with"]
    assert upload["tag_name"] == "${{ env.TAG_NAME }}"
    assert upload["fail_on_unmatched_files"] == "true"
    expected = {f"sbom-assets/sbom-{image}/*.spdx.json" for image in IMAGES}
    assert set(upload["files"].splitlines()) == expected | {"release-files/*"}
