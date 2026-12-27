"""Keep PostgreSQL versions and shared volume settings consistent across stacks.

The default path since Postgres 18 includes the major version.
Changing that path can initialise an empty cluster beside the existing one (#492).
"""

import re
from pathlib import Path

import yaml
from django.test import SimpleTestCase

REPO_ROOT = Path(__file__).resolve().parents[2]
COMPOSE_FILES = (
    "docker-compose.yml",
    "docker-compose.dev.yml",
    "docker-compose.fullstack.yml",
    "deploy/docker-compose.yml",
)
VOLUME_NAME = "postgres_data"


def _db_service(filename: str) -> dict:
    with (REPO_ROOT / filename).open() as handle:
        return yaml.safe_load(handle)["services"]["db"]


def _postgres_mount(service: dict) -> str:
    """The container path the shared volume is mounted at."""
    for entry in service.get("volumes", []):
        # Short syntax ("name:/path") is what these files use; long syntax is
        # accepted so a later reformat does not quietly skip the assertion.
        if isinstance(entry, str):
            source, _, target = entry.partition(":")
            if source == VOLUME_NAME:
                return target.split(":")[0]
        elif entry.get("source") == VOLUME_NAME:
            return entry["target"]
    raise AssertionError(f"no {VOLUME_NAME} mount found in {service.get('volumes')!r}")


class ComposePostgresVersionTests(SimpleTestCase):
    def test_compose_and_backend_ci_use_the_same_postgres_major(self):
        images = {name: _db_service(name)["image"] for name in COMPOSE_FILES}
        workflow = yaml.safe_load((REPO_ROOT / ".github/workflows/pr-quality.yml").read_text())
        images["backend CI"] = workflow["jobs"]["backend-check-test"]["services"]["postgres"]["image"]

        majors = set()
        for source, image in images.items():
            match = re.match(r"postgres:(\d+)\b", image)
            self.assertIsNotNone(match, f"{source} must pin a PostgreSQL major: {image}")
            majors.add(match[1])
        self.assertEqual(len(majors), 1, f"PostgreSQL majors differ: {images}")


class ComposePostgresVolumeTests(SimpleTestCase):
    def test_every_compose_file_mounts_the_volume_at_the_same_path(self):
        mounts = {name: _postgres_mount(_db_service(name)) for name in COMPOSE_FILES}
        self.assertEqual(
            len(set(mounts.values())),
            1,
            f"compose files disagree on the {VOLUME_NAME} mount path: {mounts}",
        )

    def test_every_compose_file_pins_the_same_pgdata(self):
        pgdata = {
            name: _db_service(name).get("environment", {}).get("PGDATA")
            for name in COMPOSE_FILES
        }
        self.assertNotIn(
            None,
            pgdata.values(),
            f"PGDATA must be pinned, not inherited from the image: {pgdata}",
        )
        self.assertEqual(len(set(pgdata.values())), 1, f"PGDATA differs: {pgdata}")

    def test_pgdata_lives_inside_the_mounted_volume(self):
        for name in COMPOSE_FILES:
            service = _db_service(name)
            mount = _postgres_mount(service)
            pgdata = service.get("environment", {}).get("PGDATA")
            with self.subTest(compose_file=name):
                self.assertIsNotNone(pgdata, f"{name} does not pin PGDATA")
                self.assertTrue(
                    pgdata.startswith(f"{mount}/"),
                    f"PGDATA {pgdata!r} is not inside the volume mounted at {mount!r}, "
                    "so the cluster would live in the container's writable layer "
                    "and vanish when the container is recreated",
                )
