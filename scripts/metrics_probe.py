"""Check a private scrape from a peer container in the image smoke test."""
import json
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from prometheus_client.parser import text_string_to_metric_families

target, path, canary = sys.argv[1:]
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
assert availability['database'] == 1
assert {'openzev_invoice_emails', 'process_resident_memory_bytes'} <= values.keys(), values.keys()
celery = {}
for key in ('workers_responding', 'queue_depth'):
    celery[key] = values.get('openzev_celery_' + key)
    assert availability[key] == int(celery[key] is not None), (availability, celery)
try:
    urlopen(target + ('/metrics' if path != '/metrics' else '/'), timeout=5)
except HTTPError as error:
    assert error.code == 404
else:
    raise AssertionError("unexpected route on metrics port")
print(json.dumps(celery))
