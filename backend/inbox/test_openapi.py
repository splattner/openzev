import pytest

from testing.openapi import openapi_snapshot, snapshot_validator


UUID = "05d7b119-d90c-42b9-89ae-94df987cd8ee"
INBOX = "/api/v1/inbox/"


def request_body(path):
    return openapi_snapshot()["paths"][INBOX + path]["post"]["requestBody"]


def test_contract_delivery_request_requires_a_body_and_exactly_one_selector():
    body = request_body("documents/deliver-contract/")
    assert body["required"] is True
    for media in body["content"].values():
        validator = snapshot_validator(media["schema"])
        assert not validator.is_valid({})
        assert not validator.is_valid({"notify": True})
        assert not validator.is_valid({"contract_issue": UUID, "participant": UUID})
        for selector in ("contract_issue", "participant"):
            validator.validate({selector: UUID})
            validator.validate({selector: UUID, "notify": True})


def test_upload_requires_a_multipart_file_and_accepts_participant_ids():
    content = request_body("documents/")["content"]
    assert set(content) == {"multipart/form-data"}
    validator = snapshot_validator(content["multipart/form-data"]["schema"])
    assert not validator.is_valid({"zev": UUID, "title": "Rules"})
    upload = {"zev": UUID, "title": "Rules", "file": "rules.pdf"}
    validator.validate(upload)
    validator.validate({**upload, "audience": "selected", "participant_ids": [UUID]})


def test_upload_errors_distinguish_field_messages_from_coded_pdf_rejections():
    response = openapi_snapshot()["paths"][INBOX + "documents/"]["post"]["responses"]["400"]
    validator = snapshot_validator(response["content"]["application/json"]["schema"])
    validator.validate({"audience": ["No recipients."]})
    validator.validate({"participant_ids": {"0": ["Invalid UUID."]}})
    validator.validate({"file": ["Required."]})
    rejection = {"code": "inbox_pdf_invalid", "detail": "Invalid PDF.", "file": ["Invalid PDF."]}
    validator.validate(rejection)
    assert not validator.is_valid({})
    assert not validator.is_valid({"code": rejection["code"], "detail": rejection["detail"]})
    assert not validator.is_valid({"code": rejection["code"], "file": rejection["file"]})


@pytest.mark.parametrize(
    ("report", "required_fields"),
    [("annual-statement", {"year": 2026}), ("financial-summary", {"year": 2026}), ("tariff-overview", {})],
)
def test_report_recipient_lists_are_optional_but_nonempty_when_supplied(report, required_fields):
    schema = request_body(f"issue/{report}/")["content"]["application/json"]["schema"]
    validator = snapshot_validator(schema)
    payload = {"zev": UUID, **required_fields}
    validator.validate(payload)
    assert not validator.is_valid({**payload, "participant_ids": []})
    validator.validate({**payload, "participant_ids": [UUID]})
