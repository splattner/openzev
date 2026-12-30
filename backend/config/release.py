"""Runtime version for installation statistics, independent of deployment settings."""

import os
import re
from pathlib import Path

_VERSION_FILE = Path(__file__).with_name("release-version")
_COMPONENT = r"(?:0|[1-9][0-9]{0,5})"
_VERSION = re.compile(rf"{_COMPONENT}\.{_COMPONENT}\.{_COMPONENT}")


def build_version(*, release: str, tag: str) -> str:
    # Only Release Images sets the marker. A branch can itself look like a tag.
    if release != "true":
        return "dev"
    if tag.startswith("v") and _VERSION.fullmatch(tag[1:]):
        return tag[1:]
    return "unknown"


def release_version() -> str:
    try:
        version = _VERSION_FILE.read_text(encoding="ascii")
    except FileNotFoundError:
        return "dev"  # Source checkout.
    except (OSError, UnicodeError):
        return "unknown"
    return version if version == "dev" or _VERSION.fullmatch(version) else "unknown"


if __name__ == "__main__":
    # Run in the backend and fullstack image builds. Never persist the raw input.
    _VERSION_FILE.write_text(
        build_version(release=os.getenv("OPENZEV_RELEASE", ""), tag=os.getenv("OCI_VERSION", "")),
        encoding="ascii",
    )
