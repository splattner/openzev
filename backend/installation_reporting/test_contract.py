import uuid

import pytest

from config import release
from testing.factories import ParticipantFactory

from . import contract, delivery

EXAMPLES = contract.DIRECTORY / "examples"


def examples(*groups):
    found = sorted(path for group in groups for path in EXAMPLES.glob(f"*/{group}/*.json"))
    assert found
    return [pytest.param(path, id=str(path.relative_to(EXAMPLES))) for path in found]


@pytest.mark.parametrize("path", examples("valid"))
def test_valid_examples_pass(path):
    assert contract.check(path.parent.parent.name, path.read_bytes())


@pytest.mark.parametrize("path", examples("schema-invalid", "rule-invalid"))
def test_invalid_examples_are_rejected(path):
    with pytest.raises(contract.ContractError):
        contract.check(path.parent.parent.name, path.read_bytes())


@pytest.mark.django_db
def test_built_report_matches_schema():
    ParticipantFactory()
    report = delivery.build_report(uuid.uuid4())
    assert contract.check("report", contract.encode(report)) == report


def test_release_pattern_matches_config_release():
    pattern = contract.validator("report").schema["properties"]["release_version"]["pattern"]
    assert pattern == f"^(?:dev|unknown|{release._VERSION.pattern})$"
