"""Mounted only in the production image smoke worker."""
from celery import shared_task


@shared_task(bind=True, max_retries=1)
def retry_once(self, canary):
    if not self.request.retries:
        raise self.retry(exc=RuntimeError(canary), countdown=0)
    from accounts.tasks import cleanup_expired_oauth_tokens

    return cleanup_expired_oauth_tokens.delay().id


def publish(request_id, canary):
    from accounts.tasks import cleanup_expired_oauth_tokens
    from audit.middleware import AuditRequestContextMiddleware
    from django.test import RequestFactory

    request = RequestFactory().get("/", HTTP_X_REQUEST_ID=request_id)
    parent = AuditRequestContextMiddleware(lambda req: retry_once.delay(canary))(request)
    child_id = parent.get(timeout=20)
    cleanup_expired_oauth_tokens.AsyncResult(child_id).get(timeout=20)
    unrelated = cleanup_expired_oauth_tokens.delay()
    unrelated.get(timeout=20)
    return parent.id, child_id, unrelated.id
