"""Public signup and reset perform the same work before returning, independent of eligibility."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import hashlib
import re
from smtplib import SMTPRecipientsRefused
from threading import Barrier
from unittest.mock import patch
from uuid import UUID

import pytest
from celery import signals
from django.core.cache import cache
from django.db import connection, connections
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts import link_mail, password_reset
from accounts.api_keys import hash_secret
from accounts.models import EmailVerificationToken, FeatureFlag, User
from accounts.session_revocation import revoke_sessions
from accounts.tasks import AccountLinkError, deliver_account_link
from accounts.throttling import AuthPasswordResetThrottle
from audit.models import AuditEvent
from config.celery import propagate_context
from config.job_alerts import send_job_alert
from config.logging import Event
from testing.helpers import authenticate, make_user

pytestmark = pytest.mark.django_db
SIGNUP = "/api/v1/auth/register/"
RESET = "/api/v1/auth/password-reset/"
EMAIL = "address@example.com"
STATUS = {SIGNUP: 201, RESET: 202}


@pytest.fixture(autouse=True)
def clean_cache():
    cache.clear()
    yield
    cache.clear()


def submit(url, email=EMAIL, **headers):
    return APIClient().post(url, {"email": email}, format="json", **headers)


def queue(url, email=EMAIL, **headers):
    with patch.object(deliver_account_link, "apply_async") as publish:
        response = submit(url, email, **headers)
    assert response.status_code == STATUS[url]
    job_id, = publish.call_args.kwargs["args"]
    assert UUID(job_id).version == 4
    publish.assert_called_once_with(args=(job_id,), expires=300, retry=False)
    return job_id


def eligible(url):
    if url == RESET:
        return make_user("address")


@pytest.mark.parametrize("url", [SIGNUP, RESET])
def test_same_public_work_for_new_existing_pending_disabled_and_repeat(url, mailoutbox):
    active = make_user("active")
    inactive = User.objects.create_user(username="disabled", email="off@example.com", is_active=False)
    pending = User.objects.create_user(username="pending", email="pending@example.com", is_active=False)
    EmailVerificationToken.objects.create(user=pending, token="old")
    passwordless = User.objects.create_user(username="oauth", email="oauth@example.com")
    attempts = [EMAIL, active.email, inactive.email, pending.email, passwordless.email, EMAIL.upper(), active.email]
    responses, queries = set(), []

    def trace(execute, sql, params, many, context):
        queries[-1].append(sql)
        return execute(sql, params, many, context)

    with (
        patch.object(deliver_account_link, "apply_async") as publish,
        patch.object(password_reset, "can_reset") as check,
        patch.object(password_reset, "issue_token") as issue,
        patch.object(link_mail.EmailMessage, "send") as send,
        connection.execute_wrapper(trace),
    ):
        for email in attempts:
            queries.append([])
            response = submit(url, email)
            assert response.status_code == STATUS[url]
            assert not response.cookies
            responses.add(response.content)
    assert len(responses) == 1
    assert all(sql == queries[0] for sql in queries)
    assert len([sql for sql in queries[0] if "accounts_user" in sql]) == 1
    assert all(sql.startswith("SELECT") and "FOR UPDATE" not in sql for sql in queries[0])
    assert publish.call_count == len(attempts)
    send.assert_not_called()
    check.assert_not_called()
    issue.assert_not_called()
    assert User.objects.count() == 4
    assert EmailVerificationToken.objects.count() == 1
    for call in reversed(publish.call_args_list):
        deliver_account_link(*call.kwargs["args"])
    assert sorted(msg.to[0] for msg in mailoutbox) == ([EMAIL, pending.email] if url == SIGNUP else [active.email])


def test_private_cache_and_broker_boundaries_preserve_language_and_audit(mailoutbox):
    user = make_user("address")
    client = APIClient()
    authenticate(client, user)
    headers = {}
    private = "private-client-value"

    def observe(**kwargs):
        propagate_context(headers=headers)

    with patch.object(deliver_account_link, "apply_async", side_effect=observe) as publish:
        response = client.post(RESET, {"email": EMAIL}, format="json", HTTP_ACCEPT_LANGUAGE="it-CH",
                               HTTP_USER_AGENT=private, HTTP_X_REQUEST_ID=private)
    assert response.status_code == 202
    assert "openzev_user_id" not in headers
    job_id, = publish.call_args.kwargs["args"]
    sealed = cache.get(link_mail._job_key(job_id))
    assert sealed
    for value in (EMAIL, hashlib.sha256(EMAIL.encode()).hexdigest(), user.password, private, "127.0.0.1"):
        assert value not in repr((headers, publish.call_args))
        assert value not in sealed
    deliver_account_link(job_id)
    assert not cache.get(link_mail._job_key(job_id))
    event = AuditEvent.objects.get(action_type="password.reset_requested")
    assert event.actor_user is None
    assert (event.request_id, event.user_agent, event.ip_address) == (private, private, "127.0.0.1")
    assert "60 minuti" in mailoutbox[0].body
    assert "token=" not in repr(event.metadata_json)


@pytest.mark.parametrize("url", [SIGNUP, RESET])
def test_broker_failure_cancels_unclaimed_job_and_allows_resubmission(url, mailoutbox, caplog):
    eligible(url)
    with patch.object(deliver_account_link, "apply_async", side_effect=OSError(EMAIL)) as publish:
        failed = submit(url)
    deliver_account_link(*publish.call_args.kwargs["args"])
    assert not mailoutbox and not EmailVerificationToken.objects.exists()
    report, = [record for record in caplog.records if record.msg == Event.LINK_QUEUE_FAILED]
    assert report.error_code == "link_publish" and report.exception_class is OSError
    assert EMAIL not in caplog.text
    ok = submit(url)
    assert (failed.status_code, failed.content) == (STATUS[url], ok.content)
    assert len(mailoutbox) == 1


def test_snapshot_failure_is_sanitized_and_allows_resubmission(mailoutbox, caplog):
    with patch.object(link_mail, "_account", side_effect=RuntimeError(EMAIL)), patch.object(
        deliver_account_link, "apply_async"
    ) as publish:
        failed = submit(SIGNUP)
    publish.assert_not_called()
    report, = [record for record in caplog.records if record.msg == Event.LINK_QUEUE_FAILED]
    assert report.error_code == "link_prepare" and report.exception_class is RuntimeError
    assert EMAIL not in caplog.text
    accepted = submit(SIGNUP)
    assert failed.status_code == accepted.status_code == 201 and failed.content == accepted.content
    assert len(mailoutbox) == 1


@pytest.mark.parametrize("url", [SIGNUP, RESET])
def test_lost_publish_ack_after_claim_cannot_reopen_the_slot(url, mailoutbox):
    eligible(url)

    def publish(**options):
        deliver_account_link(*options["args"])
        raise OSError("lost acknowledgement")

    with patch.object(deliver_account_link, "apply_async", side_effect=publish):
        assert submit(url).status_code == STATUS[url]
    submit(url)
    assert len(mailoutbox) == 1


@pytest.mark.parametrize("url", [SIGNUP, RESET])
@pytest.mark.parametrize("error", [None, OSError(f"sensitive {EMAIL} token=secret")])
def test_delivery_failure_is_sanitized_and_only_a_new_request_can_retry(url, error, mailoutbox, caplog):
    eligible(url)
    job_id = queue(url)
    with patch.object(link_mail.EmailMessage, "send", side_effect=error, return_value=0) as send:
        result = deliver_account_link.apply(args=(job_id,), throw=False)
    assert result.failed() and isinstance(result.result, AccountLinkError)
    assert result.result.__context__ is None
    assert EMAIL not in caplog.text + repr(result.result)
    assert "token=secret" not in caplog.text + str(result.traceback)
    send.assert_called_once()
    assert not AuditEvent.objects.filter(action_type="password.reset_requested").exists()
    deliver_account_link(job_id)
    assert not mailoutbox
    submit(url)
    assert len(mailoutbox) == 1


def test_anonymous_recipient_refusals_share_one_sanitized_operator_alert(settings, caplog):
    settings.JOB_FAILURE_ALERT_EMAIL = "ops@example.com"
    with patch.object(send_job_alert, "apply_async") as alert:
        for email in (EMAIL, "another@example.com"):
            job_id = queue(SIGNUP, email=email)
            error = SMTPRecipientsRefused({email: (550, b"sensitive relay error")})
            with patch.object(link_mail.EmailMessage, "send", side_effect=error):
                assert deliver_account_link.apply(args=(job_id,), throw=False).failed()
    alert.assert_called_once()
    assert alert.call_args.kwargs["args"][0] == deliver_account_link.name
    for private in (EMAIL, "another@example.com", "sensitive relay error"):
        assert private not in repr(alert.call_args) + caplog.text


@pytest.mark.parametrize("url,purpose", [(SIGNUP, link_mail.SIGNUP), (RESET, link_mail.RESET)])
def test_only_claimed_requests_hold_the_full_cooldown_from_submission(url, purpose, mailoutbox, caplog):
    # The existing address is eligible only for reset, the new address only for signup.
    existing = make_user("existing").email
    now = timezone.now().timestamp()
    with patch("time.time", return_value=now) as clock, patch.object(link_mail, "time", clock):
        lost = queue(url)
        clock.return_value = now + 301
        deliver_account_link(lost)
        assert Event.LINK_REQUEST_MISSING in caplog.messages
        assert lost not in caplog.text
        assert not mailoutbox

        submitted = clock.return_value
        owners = {link_mail._slot(purpose, email): queue(url, email) for email in (EMAIL, existing)}
        clock.return_value = submitted + 240
        for job_id in owners.values():
            deliver_account_link(job_id)
        assert len(mailoutbox) == 1
        clock.return_value = submitted + 899
        for slot, owner in owners.items():
            assert cache.get(slot) == owner
        clock.return_value = submitted + 901
        assert all(cache.get(slot) is None for slot in owners)


def test_expired_link_task_warns_without_request_data(caplog):
    signals.task_revoked.send(sender=deliver_account_link, expired=False, request=EMAIL)
    signals.task_revoked.send(sender=send_job_alert, expired=True, request=EMAIL)
    assert Event.LINK_REQUEST_EXPIRED not in caplog.messages
    signals.task_revoked.send(sender=deliver_account_link, expired=True, request=EMAIL)
    assert caplog.messages.count(Event.LINK_REQUEST_EXPIRED) == 1
    assert EMAIL not in caplog.text


@pytest.mark.parametrize("url", [SIGNUP, RESET])
def test_evicted_replaced_or_unreadable_job_cannot_issue(url, mailoutbox):
    eligible(url)
    job_id = queue(url)
    key = link_mail._job_key(job_id)
    sealed = cache.get(key)
    cache.delete(key)
    deliver_account_link(job_id)
    cache.set(key, sealed, 300)
    with override_settings(SECRET_KEY="rotated-key"):
        with pytest.raises(AccountLinkError):
            deliver_account_link(job_id)
    cache.clear()
    newer = queue(url)
    cache.set(key, sealed, 300)
    deliver_account_link(job_id)
    assert not mailoutbox and not EmailVerificationToken.objects.exists()
    deliver_account_link(newer)
    assert len(mailoutbox) == 1


@pytest.mark.parametrize("url,expected", [(SIGNUP, 503), (RESET, 202)])
def test_failed_cache_write_does_not_publish_or_leak_a_reservation(url, expected, mailoutbox):
    eligible(url)
    with patch.object(cache, "set", side_effect=OSError("down")), patch.object(deliver_account_link, "apply_async") as publish:
        response = submit(url)
        assert response.status_code == expected
        if url == SIGNUP:
            assert response.data["code"] == "registration_unavailable"
    publish.assert_not_called()
    assert not mailoutbox and not EmailVerificationToken.objects.exists()
    submit(url)
    assert len(mailoutbox) == 1


def test_post_send_audit_failure_keeps_cooldown_and_never_replays(mailoutbox, caplog):
    make_user("address")
    job_id = queue(RESET)
    with patch.object(link_mail, "record_audit_event", side_effect=RuntimeError(EMAIL)):
        with pytest.raises(AccountLinkError):
            deliver_account_link(job_id)
    report, = [record for record in caplog.records if record.msg == Event.LINK_RECORD_FAILED]
    assert report.exception_class is RuntimeError
    assert EMAIL not in caplog.text
    assert Event.LINK_DELIVERY_FAILED not in caplog.messages
    deliver_account_link(job_id)
    submit(RESET)
    assert len(mailoutbox) == 1


@pytest.mark.parametrize("change", ["password", "revoked", "inactive", "moved", "reassigned", "created", "activated"])
def test_reset_never_follows_a_changed_account(change, mailoutbox):
    if change != "created":
        user = make_user("address")
        if change == "activated":
            User.objects.filter(pk=user.pk).update(is_active=False)
    job_id = queue(RESET)
    if change == "created":
        make_user("address")
    elif change == "password":
        user.set_password("different-password")
        user.save()
    elif change == "revoked":
        revoke_sessions(user)
    elif change in ("activated", "inactive"):
        User.objects.filter(pk=user.pk).update(is_active=change == "activated")
    else:
        User.objects.filter(pk=user.pk).update(email="moved@example.com")
        if change == "reassigned":
            User.objects.create_user(username="other", email=EMAIL, password="password")
    with patch.object(password_reset, "issue_token") as issue:
        deliver_account_link(job_id)
    issue.assert_not_called()
    assert not mailoutbox


@pytest.mark.parametrize("change", ["disabled", "cancelled", "removed", "moved", "invited"])
def test_delayed_signup_cannot_recreate_or_repurpose_an_account(change, mailoutbox):
    user = User.objects.create_user(username="pending", email=EMAIL, is_active=False)
    old = EmailVerificationToken.objects.create(user=user, token="old")
    job_id = queue(SIGNUP)
    if change == "disabled":
        FeatureFlag.objects.update_or_create(name=FeatureFlag.ZEV_SELF_REGISTRATION_ENABLED, defaults={"enabled": False})
    elif change == "removed":
        user.delete()
    elif change == "moved":
        User.objects.filter(pk=user.pk).update(email="moved@example.com")
    elif change == "invited":
        EmailVerificationToken.objects.create(user=user, token="invitation", purpose="invitation")
    else:
        old.delete()
    deliver_account_link(job_id)
    assert not mailoutbox
    assert User.objects.count() == (0 if change == "removed" else 1)
    assert not EmailVerificationToken.objects.exclude(token_hash__in=[hash_secret("old"), hash_secret("invitation")]).exists()


@pytest.mark.parametrize("url", [SIGNUP, RESET])
def test_job_deadline_is_rechecked_after_lock_wait(url, mailoutbox, caplog):
    eligible(url)
    job_id = queue(url)
    now = timezone.now().timestamp()

    def delay_user_read(execute, sql, params, many, context):
        result = execute(sql, params, many, context)
        if "accounts_user" in sql:
            clock.return_value = now + 301
        return result

    with patch.object(link_mail, "time", return_value=now) as clock, connection.execute_wrapper(delay_user_read):
        deliver_account_link(job_id)
    assert not mailoutbox and not EmailVerificationToken.objects.exists()
    assert Event.LINK_REQUEST_EXPIRED in caplog.messages
    submit(url)
    assert len(mailoutbox) == 1


def test_expiry_after_claim_is_a_warning_and_allows_retry(mailoutbox, caplog):
    job_id = queue(SIGNUP)
    now = timezone.now().timestamp()
    claim = link_mail.delete_if_value

    def slow_claim(key, value):
        result = claim(key, value)
        if key == link_mail._job_key(job_id):
            clock.return_value = now + 301
        return result

    with (
        patch("time.time", return_value=now) as clock,
        patch.object(link_mail, "time", clock),
        patch.object(link_mail, "delete_if_value", side_effect=slow_claim),
    ):
        deliver_account_link(job_id)
        assert Event.LINK_REQUEST_EXPIRED in caplog.messages
        assert Event.LINK_DELIVERY_FAILED not in caplog.messages
        assert not mailoutbox and not User.objects.exists()
        # Keep the cache clock after expiry for the fresh request.
        submit(SIGNUP)
        assert len(mailoutbox) == 1


@pytest.mark.parametrize("new_owner", [None, "newer"])
def test_lost_reservation_after_render_never_sends(new_owner, mailoutbox, caplog):
    job_id = queue(SIGNUP)
    slot = link_mail._slot(link_mail.SIGNUP, EMAIL)
    render = link_mail._verification_message

    def lose_slot(*args, **kwargs):
        message = render(*args, **kwargs)
        if new_owner is None:
            cache.delete(slot)
        else:
            cache.set(slot, new_owner)
        return message

    with patch.object(link_mail, "_verification_message", side_effect=lose_slot):
        deliver_account_link(job_id)
    assert not mailoutbox
    assert cache.get(slot) == new_owner
    assert (Event.LINK_RESERVATION_MISSING in caplog.messages) == (new_owner is None)
    assert EMAIL not in caplog.text


@pytest.mark.parametrize("delay", ["insert", "render"])
def test_expiry_during_signup_rolls_back_pending_writes_or_skips_handoff(delay, mailoutbox, caplog):
    job_id = queue(SIGNUP)
    operation = "_create_pending_user" if delay == "insert" else "_verification_message"
    original = getattr(link_mail, operation)
    now = timezone.now().timestamp()

    def slow(*args, **kwargs):
        result = original(*args, **kwargs)
        clock.return_value = now + 301
        return result

    with (
        patch.object(link_mail, "time", return_value=now) as clock,
        patch.object(link_mail, operation, side_effect=slow) as step,
    ):
        deliver_account_link(job_id)
    step.assert_called_once()
    assert not mailoutbox
    # Rendering follows commit. In that case preserve the pending state for a later resend.
    assert User.objects.exists() == EmailVerificationToken.objects.exists() == (delay == "render")
    assert Event.LINK_REQUEST_EXPIRED in caplog.messages
    submit(SIGNUP)
    assert len(mailoutbox) == EmailVerificationToken.objects.count() == 1


@pytest.mark.parametrize("url", [SIGNUP, RESET])
def test_expiry_starts_at_issuance(url, mailoutbox):
    user = eligible(url)
    job_id = queue(url)
    issued = timezone.now() + timedelta(minutes=4)
    with (
        patch("django.utils.timezone.now", return_value=issued),
        patch("django.core.signing.time.time", return_value=issued.timestamp()),
    ):
        deliver_account_link(job_id)
    token = re.search(r"token=(\S+)", mailoutbox[0].body).group(1)
    if url == SIGNUP:
        assert EmailVerificationToken.objects.get(token_hash=hash_secret(token)).created_at == issued
    else:
        with patch("django.core.signing.time.time", return_value=issued.timestamp() + 3590):
            assert password_reset.resolve_token(token) == user


def test_failed_ip_check_cannot_enqueue_and_retry_after_still_works():
    with (
        patch.object(AuthPasswordResetThrottle, "THROTTLE_RATES", {"auth_password_reset": "1/hour"}),
        patch.object(deliver_account_link, "apply_async") as publish,
    ):
        with patch.object(cache, "get", side_effect=OSError("down")):
            failed = submit(RESET)
        ok = submit(RESET)
        limited = submit(RESET)
    assert failed.status_code == ok.status_code == 202 and failed.content == ok.content
    publish.assert_called_once()
    assert limited.status_code == 429
    assert limited.data["params"] == {"wait_seconds": int(limited["Retry-After"])}


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("url", [SIGNUP, RESET])
def test_concurrent_submissions_and_duplicate_task_deliver_once(url, mailoutbox):
    if connection.vendor != "postgresql":
        pytest.skip("Concurrent database requests require PostgreSQL")
    eligible(url)
    ready = Barrier(2)

    def run(action):
        try:
            ready.wait(timeout=10)
            return action()
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        with patch("accounts.link_mail.deliver_account_link") as task:
            results = list(pool.map(run, [lambda: submit(url), lambda: submit(url, EMAIL.upper())]))
        assert [r.status_code for r in results] == [STATUS[url]] * 2
        assert results[0].content == results[1].content
        assert task.apply_async.call_count == 2
        for call in task.apply_async.call_args_list:
            list(pool.map(run, [lambda: deliver_account_link(*call.kwargs["args"])] * 2))
    assert len(mailoutbox) == 1
    if url == SIGNUP:
        assert User.objects.count() == EmailVerificationToken.objects.count() == 1
    else:
        assert AuditEvent.objects.filter(action_type="password.reset_requested").count() == 1
