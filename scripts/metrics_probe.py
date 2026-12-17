"""Check a private scrape from a peer container in the image smoke test."""
import json
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from prometheus_client.parser import text_string_to_metric_families

target, path, canary, role = sys.argv[1:]
deadline = time.monotonic() + 45
while True:
    try:
        with urlopen(target + path + '?secret=' + canary, timeout=10) as response:
            assert response.headers.get_content_type() == 'text/plain'
            text = response.read().decode()
        break
    except HTTPError:
        raise
    except (URLError, TimeoutError, ConnectionError):
        if time.monotonic() > deadline:
            raise
        time.sleep(0.2)
assert canary not in text
samples = [sample for family in text_string_to_metric_families(text) for sample in family.samples]
values = {sample.name: sample.value for sample in samples}
availability = {sample.labels['collector']: sample.value for sample in samples
                if sample.name == 'openzev_metrics_collection_success'}
celery = {}
assert all("pid" not in sample.labels for sample in samples)
if role in ("worker", "beat"):
    assert not availability and "openzev_invoice_emails" not in values
    if role == "worker":
        attempts = [s for s in samples if s.name == "openzev_celery_task_attempts_total"
                    and s.labels["task"] == "logging_probe.retry_once"]
        assert {s.labels["outcome"]: s.value for s in attempts} == {"success": 1, "retry": 1}, attempts
        assert "openzev_celery_beat_last_tick_timestamp_seconds" not in values
    else:
        assert 0 <= time.time() - values["openzev_celery_beat_last_tick_timestamp_seconds"] < 60
        assert "openzev_celery_task_attempts_total" not in values
else:
    assert availability['database'] == 1
    assert {'openzev_invoice_emails', 'process_resident_memory_bytes'} <= values.keys(), values.keys()
    for key in ('workers_responding', 'queue_depth'):
        celery[key] = values.get('openzev_celery_' + key)
        assert availability[key] == int(celery[key] is not None), (availability, celery)
    requests = [s for s in samples if s.name == "openzev_http_request_duration_seconds_count"]
    if role == "web":
        assert availability["workload"] == 1
        assert any(s.labels == {"method": "GET", "view": "token_obtain_pair", "status": "405"}
                   and s.value >= 1 for s in requests), requests
    else:
        assert not requests
try:
    urlopen(target + ('/metrics' if path != '/metrics' else '/'), timeout=5)
except HTTPError as error:
    assert error.code == 404
else:
    raise AssertionError("unexpected route on metrics port")
print(json.dumps(celery))
