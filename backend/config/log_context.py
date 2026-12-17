"""Correlation only. Do not read request bodies, cookies, query data or lazy relations."""
from contextvars import ContextVar
from dataclasses import dataclass
from hashlib import sha256
import re
from uuid import UUID

from django.utils.functional import LazyObject

from audit.constants import REQUEST_ID_PATTERN

_UUID = re.compile(r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}")
_FINGERPRINT = re.compile(r"sha256-[0-9a-f]{32}")
_NAME = re.compile(r"[a-zA-Z_][a-zA-Z0-9_.:-]{0,127}")


def uuid_string(value):
    if type(value) is UUID:
        return str(value)
    if type(value) is str and _UUID.fullmatch(value):
        return value


def correlation_key(value, *, from_client=False):
    """Fingerprint client input once, including UUIDs and fingerprint lookalikes."""
    if type(value) is not str or not REQUEST_ID_PATTERN.fullmatch(value):
        return None
    if not from_client and (_UUID.fullmatch(value) or _FINGERPRINT.fullmatch(value)):
        return value
    return "sha256-" + sha256(value.encode("ascii")).hexdigest()[:32]


def code_name(value):
    if type(value) is str and _NAME.fullmatch(value):
        return value


def account_id(value):
    if type(value) is int and 0 < value < 2**63:
        return value


@dataclass(frozen=True)
class LogContext:
    request_id: str | None = None
    request: object | None = None
    user_id: int | None = None
    task_name: str | None = None
    task_id: str | None = None
    correlation_id: str | None = None

    def fields(self):
        # DRF sets the underlying HttpRequest.user *after* middleware runs.
        # Looking up an unresolved session would perform I/O, possibly while
        # already logging a database failure.
        user_id = self.user_id
        if self.request is not None:
            attrs = vars(self.request)
            user = attrs.get("user")
            if issubclass(type(user), LazyObject):
                user = attrs.get("_cached_user")
            if user is not None and getattr(user, "is_authenticated", False):
                user_id = account_id(getattr(user, "pk", None))
        return {key: value for key, value in {
            "request_id": self.request_id,
            "user_id": user_id,
            "task_name": self.task_name,
            "task_id": self.task_id,
            "correlation_id": self.correlation_id,
        }.items() if value is not None}


current_context = ContextVar("openzev_log_context", default=LogContext())
