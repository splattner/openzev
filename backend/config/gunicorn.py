"""Do not construct Gunicorn's access atoms, which include credentials and raw URLs."""
from gunicorn.glogging import Logger

from .logging import log_access


class AccessLogger(Logger):
    def access(self, resp, req, environ, request_time):
        if not self.access_log_enabled:
            return
        # Early failures can bypass Django and have no response status yet.
        raw = str(getattr(resp, "status", "")).partition(" ")[0]
        status = int(raw) if len(raw) == 3 and raw.isdecimal() else None
        log_access(
            self.access_log.name,
            environ.get("openzev.access", {}),
            environ.get("REQUEST_METHOD"),
            status if status and 100 <= status <= 599 else None,
            request_time.total_seconds(),
        )
