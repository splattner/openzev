"""Primary reads and atomic reservations for Django RedisCache and LocMemCache.

Uses backend internals. Integration tests cover the pinned Django version.
"""
import pickle

from django.core.cache import caches
from django.core.cache.backends.locmem import LocMemCache
from django.core.cache.backends.redis import RedisCache
from django.core.exceptions import ImproperlyConfigured


def get_primary(key: str):
    """Read a just-written value without relying on replica synchronization."""
    backend = caches["default"]
    if isinstance(backend, RedisCache):
        key = backend.make_and_validate_key(key)
        value = backend._cache.get_client(key, write=True).get(key)
        return None if value is None else backend._cache._serializer.loads(value)
    if isinstance(backend, LocMemCache):
        return backend.get(key)
    raise ImproperlyConfigured("Account link delivery requires Django RedisCache")


def delete_if_value(key: str, value: str) -> bool:
    """Delete an owned reservation atomically. Unsupported backends retain it."""
    return _update_if_value(key, value, None)


def touch_if_value(key: str, value: str, timeout: int) -> bool:
    """Set the timeout only while the caller still owns the reservation."""
    return _update_if_value(key, value, timeout)


def _update_if_value(key: str, value: str, timeout: int | None) -> bool:
    backend = caches["default"]
    key = backend.make_and_validate_key(key)
    if isinstance(backend, RedisCache):
        client = backend._cache.get_client(key, write=True)
        args = [backend._cache._serializer.dumps(value)]
        if timeout is not None:
            args.append(timeout)
        return bool(client.eval(
            "if redis.call('get', KEYS[1]) ~= ARGV[1] then return 0 end "
            "if ARGV[2] then return redis.call('expire', KEYS[1], ARGV[2]) end "
            "return redis.call('del', KEYS[1])",
            1, key, *args,
        ))
    if isinstance(backend, LocMemCache):
        with backend._lock:
            if backend._has_expired(key) or pickle.loads(backend._cache[key]) != value:
                return False
            if timeout is None:
                return backend._delete(key)
            backend._expire_info[key] = backend.get_backend_timeout(timeout)
            return True
    return False
