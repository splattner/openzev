"""Measure real mmap growth across worker replacements in a bounded tmpfs."""
import os
from pathlib import Path
import sys
from time import monotonic
from types import SimpleNamespace

from config.workload_metrics import record_response
from metrics_http import _workloads, writer_active

capacity = int(sys.argv[1])
directory = Path(os.environ["PROMETHEUS_MULTIPROC_DIR"])
assert os.getuid() == 10001 and writer_active()
response = SimpleNamespace(status_code=200)
for generation in range(1, 201):
    pid = os.fork()
    if not pid:
        for index in range(256):
            request = SimpleNamespace(method="GET", resolver_match=SimpleNamespace(view_name=f"view_{index}"))
            record_response(request, response, 0.1)
        os._exit(0)
    assert os.waitpid(pid, 0)[1] == 0, "Storage pressure killed a writer"
    space = os.statvfs(directory)
    free = space.f_bavail * space.f_frsize
    used = (space.f_blocks - space.f_bfree) * space.f_frsize
    if not writer_active():
        break
    if capacity > 2 and (generation == 12 or free < 2 * 1024 * 1024):
        started = monotonic()
        output = _workloads()
        print(f"{generation} writers, {used} bytes used, scrape took {monotonic() - started:.3f}s")
        counts = [line for line in output.splitlines() if line.startswith(b"openzev_http_request_duration_seconds_count{")]
        assert len(counts) == 256 and all(line.endswith(f" {generation}.0".encode()) for line in counts)
        if free < 2 * 1024 * 1024:
            break

print(f"Metrics storage: {generation} writers, {used} bytes used on {capacity} MiB, active={writer_active()}")
if capacity == 2:
    assert not writer_active() and free > 0
else:
    assert writer_active() and generation >= 12 and free < 2 * 1024 * 1024
