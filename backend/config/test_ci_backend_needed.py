"""Check when scripts/ci_backend_needed.py lets a pull request skip the backend tests."""

import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = runpy.run_path(str(ROOT / "scripts" / "ci_backend_needed.py"))


@pytest.mark.parametrize("paths, needed", [
    (["frontend/src/main.tsx", "frontend/package-lock.json"], False),
    (["frontend/src/main.tsx", "docs/user-guide/index.md", "AGENTS.md"], False),
    (["frontend/src/main.tsx", "backend/zev/models.py"], True),
    (["frontend/src/main.tsx", "docker-compose.yml"], True),
    (["frontend/tests/fixtures/tariff-validation-errors.json"], True),
    (["frontend/nginx.compose.conf"], True),
    ([".github/workflows/pr-quality.yml"], True),
    (["design/tokens.json"], True),
    (["docs/adr/README.md"], True),
    ([], True),
])
def test_backend_needed(paths, needed):
    assert SCRIPT["backend_needed"](paths) is needed


def test_files_the_backend_reads_still_exist():
    for path in SCRIPT["READ_BY_BACKEND"]:
        assert (ROOT / path).exists(), path
