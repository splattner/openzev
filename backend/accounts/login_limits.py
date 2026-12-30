"""Atomic admission to the password step. Never hold a cache lock while hashing."""

from contextlib import contextmanager
from ipaddress import ip_address, ip_network
import logging
import secrets
from threading import Lock
from time import time

from django.conf import settings
from django.core.cache import InvalidCacheBackendError, caches
from django.core.cache.backends.locmem import LocMemCache
from django.core.cache.backends.redis import RedisCache
from django.utils.crypto import salted_hmac
from redis.exceptions import RedisError, WatchError
from rest_framework.exceptions import APIException, Throttled

from config.client_ip import client_ip
from config.logging import Event
from config.workload_metrics import record_rejection

logger = logging.getLogger(__name__)
_local_lock = Lock()
WINDOW = 15 * 60
MAX_ATTEMPTS = 16


class LoginUnavailable(APIException):
    status_code = 503
    default_code = "login_unavailable"
    default_detail = {
        "code": default_code,
        "detail": "Sign-in is temporarily unavailable. Try again later.",
    }


def _unavailable(exc):
    logger.error(Event.LOGIN_LIMIT_UNAVAILABLE, extra={"exception_class": type(exc)})
    raise LoginUnavailable from None


def _redis_update(backend, keys, ttl, change):
    """Use Django's key format and serializer on the primary for the whole transaction."""
    physical = {key: backend.make_and_validate_key(key) for key in keys}
    try:
        client = backend._cache.get_client(write=True)
    except ValueError as exc:
        # redis-py parses CACHE_URL lazily. Never log the URL or the error text.
        _unavailable(exc)
    serializer = backend._cache._serializer
    with client.pipeline() as pipe:
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                pipe.watch(*physical.values())
                values = pipe.mget(list(physical.values()))
                updates, result = change({
                    key: serializer.loads(raw) if raw is not None else None
                    for key, raw in zip(physical, values, strict=True)
                })
                if not updates:
                    return result
                pipe.multi()
                for key, state in updates.items():
                    if state is None:
                        pipe.delete(physical[key])
                    else:
                        pipe.set(physical[key], serializer.dumps(state), ex=ttl)
                pipe.execute()
                return result
            except WatchError as exc:
                # Only a null EXEC confirms a conflict. redis-py also raises
                # WatchError on connection loss after a possible commit.
                if exc.args != ("Watched variable changed.",) or attempt == MAX_ATTEMPTS:
                    raise


def _update(keys, ttl, change):
    """Apply the writes returned by change atomically, or refuse admission."""
    try:
        backend = caches["default"]
        if isinstance(backend, RedisCache):
            return _redis_update(backend, keys, ttl, change)
        if not isinstance(backend, LocMemCache):
            raise InvalidCacheBackendError
        # The test backend shares storage only within this process.
        with _local_lock:
            updates, result = change({key: backend.get(key) for key in keys})
            for key, state in updates.items():
                if state is None:
                    backend.delete(key)
                else:
                    backend.set(key, state, timeout=ttl)
            return result
    except (InvalidCacheBackendError, RedisError, OSError) as exc:
        _unavailable(exc)


def _digest(value):
    return salted_hmac("accounts.login.v1", value, algorithm="sha256").hexdigest()


def network_key(request):
    address = client_ip(request)
    if address:
        addr = ip_address(address)
        if addr.version == 6:
            addr = addr.ipv4_mapped or ip_network((addr, 64), strict=False).network_address
        address = str(addr)
    else:
        logger.warning(Event.LOGIN_ADDRESS_UNAVAILABLE)
    return "login:v1:network:" + _digest(address or "unknown")


def network_wait(key, limit, duration):
    """Charge every request, including successful and malformed ones, or return its wait."""
    def charge(records):
        now = time()
        recent = [stamp for stamp in records[key] or () if stamp > now - duration]
        if len(recent) >= limit:
            return {}, recent[-limit] + duration - now if limit > 0 else duration
        return {key: [*recent, now]}, None

    return _update([key], duration, charge)


def _remaining_wait(history, delays, now):
    # Check the last admission before discarding older attempts that
    # have since left the window. Their expiry cannot shorten this wait.
    if not history:
        return 0
    delay = delays[min(len(history), len(delays)) - 1]
    return history[-1][1] + delay - now


@contextmanager
def password_attempt(account, *, email, username):
    """Reserve before verification. Only the supplied alias can cause a visible 429."""
    delays = settings.LOGIN_FAILURE_DELAYS
    if not delays:
        yield True
        return

    alias = "email" if email else "username"
    name = _digest(f"{alias}:{email.lower() or username}")
    # Public timing depends only on the submission, even if the database
    # and Python disagree about which spellings refer to the same address.
    public = "login:v1:name:" + name[:4]
    tags = {public: name}
    if account is not None:
        # Recovery starts a new private budget without signalling a reset.
        tag = _digest(f"user:{account.pk}:{account.session_version}")
        tags["login:v1:password:account:" + tag] = tag

    def admit(records):
        now = time()
        updates = {}
        tickets = {}
        for key, tag in tags.items():  # Always check the public schedule first.
            record = records[key]
            history = record[1] if record and record[0] == tag else []
            wait = _remaining_wait(history, delays, now)
            if wait > 0:
                if key == public:
                    raise Throttled(wait=wait)
                # Charge only the submitted name during a private delay.
                return updates, None
            recent = [entry for entry in history if entry[1] > now - WINDOW]
            tickets[key] = secrets.token_bytes(16)
            updates[key] = (tag, [*recent, (tickets[key], now)][-len(delays):])
        return updates, tickets

    try:
        tickets = _update(tags, WINDOW, admit)
    except Throttled:
        record_rejection("auth_login")
        raise
    if tickets is None:
        record_rejection("auth_login")
        yield False
        return
    yield True

    # Only reached after a verified password. A late success must preserve
    # reservations made after it, including any from a fresh window.
    def forgive(records):
        updates = {}
        for key, ticket in tickets.items():
            if record := records[key]:
                tag, history = record
                for index, (token, _) in enumerate(history):
                    if token == ticket:
                        later = history[index + 1:]
                        updates[key] = (tag, later) if later else None
                        break
        return updates, None

    try:
        _update(tags, WINDOW, forgive)
    except LoginUnavailable:
        # Admission succeeded. A failed cleanup leaves the short delay in place.
        pass
