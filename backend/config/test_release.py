"""Only a tagged release build can produce a numeric runtime version."""

import runpy
from shutil import copyfile

import pytest

from . import release


@pytest.mark.parametrize("tag", [
    "", "main", "feature/private-customer", "1.32.0", "v01.32.0", "v1.32.0-rc.1",
    "v1.32.0+private", "v1.32.0\n", "v1.32.０", "v1234567.0.0",
])
def test_ambiguous_release_tag_is_unknown(tag):
    assert release.build_version(release="true", tag=tag) == "unknown"


@pytest.mark.parametrize(("marker", "tag", "expected"), [
    ("true", "v0.0.0", "0.0.0"),
    ("true", "v999999.0.0", "999999.0.0"),
    ("TRUE", "v1.32.0", "dev"),
    ("1", "v1.32.0", "dev"),
])
def test_release_tag_boundaries_and_exact_marker(marker, tag, expected):
    assert release.build_version(release=marker, tag=tag) == expected


def test_runtime_version_only_uses_release_build_inputs(tmp_path, monkeypatch):
    path = tmp_path / "release-version"
    monkeypatch.setattr(release, "_VERSION_FILE", path)
    monkeypatch.setenv("OPENZEV_VERSION", "v2.3.4")
    assert release.release_version() == "dev"
    script = copyfile(release.__file__, tmp_path / "release.py")
    monkeypatch.setenv("OCI_VERSION", "v1.32.0")
    monkeypatch.setenv("OPENZEV_RELEASE", "false")
    runpy.run_path(str(script), run_name="__main__")
    assert path.read_text() == "dev"
    monkeypatch.setenv("OPENZEV_RELEASE", "true")
    runpy.run_path(str(script), run_name="__main__")
    assert release.release_version() == "1.32.0"
    path.write_text("private-branch")
    assert release.release_version() == "unknown"
    path.write_bytes(b"\xff")
    assert release.release_version() == "unknown"
