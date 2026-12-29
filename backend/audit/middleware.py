import uuid
from time import monotonic

from config.client_ip import client_ip
from config.log_context import LogContext, correlation_key, current_context
from config.logging import log_access
from config.workload_metrics import record_response
from zev.access import audit_access_scope

from .constants import REQUEST_ID_PATTERN


class AuditRequestContextMiddleware:
    """Attach request-level metadata used by the audit service."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        raw_request_id = request.headers.get("X-Request-ID")
        if raw_request_id and REQUEST_ID_PATTERN.fullmatch(raw_request_id):
            request.audit_request_id = raw_request_id
            log_id = correlation_key(raw_request_id, from_client=True)
        else:
            request.audit_request_id = str(uuid.uuid4())
            log_id = request.audit_request_id
        request.audit_ip_address = client_ip(request)
        request.audit_user_agent = (request.META.get("HTTP_USER_AGENT") or "")[:500]
        request.audit_source = "api"
        context = LogContext(request_id=log_id, request=request)
        token = current_context.set(context)
        start = monotonic()
        try:
            with audit_access_scope():
                response = self.get_response(request)
            seconds = monotonic() - start
            if hasattr(response, "status_code"):
                record_response(request, response, seconds)
            # WSGIRequest.META is the server's environ. Gunicorn writes access
            # logs after our context has been reset, including for streaming responses.
            fields = context.fields()
            fields["view"] = getattr(getattr(request, "resolver_match", None), "url_name", None)
            if "gunicorn.socket" in request.META:
                request.META["openzev.access"] = fields
            elif hasattr(response, "status_code"):
                log_access("openzev.access", fields, request.method, response.status_code, seconds)
            return response
        finally:
            current_context.reset(token)
