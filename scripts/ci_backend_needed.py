"""Decide whether a pull request needs the backend tests.

Reads changed paths on stdin and prints a GitHub Actions output:
backend=true|false. The tests are skipped only when every changed file is
frontend code or prose; anything else (Dockerfiles, workflows, scripts) runs
them. The frontend tests have no such filter, because they scan the backend
source for audit events, templates, colors and API types.
"""

import sys

# Prose, as in the paths-ignore list of pr-quality.yml.
PROSE_DIRS = ("docs/", ".claude/")

# Frontend files that backend tests read. Add to these when a test starts
# reading another one; the nightly run has no filter and catches a missing
# entry after the merge.
READ_BY_BACKEND = (
    "frontend/nginx.compose.conf",
    "frontend/tests/fixtures/",
)


def backend_needed(paths):
    code = [p for p in paths if not p.startswith(PROSE_DIRS) and not p.endswith(".md")]
    # The workflow does not start for prose alone, so no code is a fault: run.
    return not code or any(not p.startswith("frontend/") or p.startswith(READ_BY_BACKEND) for p in code)


if __name__ == "__main__":
    print(f"backend={str(backend_needed(sys.stdin.read().splitlines())).lower()}")
