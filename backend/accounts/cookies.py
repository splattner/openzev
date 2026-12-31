"""Auth cookie names and helpers. ``set_auth_cookies`` also issues the CSRF cookie."""

from datetime import timedelta

from django.conf import settings
from django.core.handlers.wsgi import WSGIRequest, get_str_from_wsgi
from django.middleware.csrf import get_token

from .api_keys import hash_secret

ACCESS_COOKIE = "openzev_access"
REFRESH_COOKIE = "openzev_refresh"
ADMIN_ACCESS_COOKIE = "openzev_admin_access"
ADMIN_REFRESH_COOKIE = "openzev_admin_refresh"

OAUTH_BINDING_COOKIE = "openzev_oauth_binding"
OAUTH_BINDING_PATH = "/api/v1/auth/oauth/callback/"


def cookie_name(name: str) -> str:
    return "__Host-" + name if settings.SESSION_COOKIE_SECURE else name


def read_cookie(request, name: str) -> str | None:
    # Never promote a legacy (potentially parent-domain) credential.
    return request.COOKIES.get(cookie_name(name))


def _require_exact_cookie_names(request):
    """Reject ambiguous names before Django sessions, CSRF or JWTs use them."""
    # Match Django's decoding, but accept only space/tab between pairs and no duplicate names.
    raw = (
        get_str_from_wsgi(request.META, "HTTP_COOKIE", "")
        if isinstance(request, WSGIRequest) else request.META.get("HTTP_COOKIE", "")
    )
    seen = set()
    for pair in raw.split(";"):
        key, separator, _ = pair.partition("=")
        name = key.strip()
        if not separator or not name.startswith("__Host-"):
            continue
        if key.lstrip(" \t") != name or name in seen:
            request.COOKIES.pop(name, None)
        seen.add(name)


def retire_legacy_jwts(request, response):
    if settings.SESSION_COOKIE_SECURE:
        for name in (ACCESS_COOKIE, REFRESH_COOKIE, ADMIN_ACCESS_COOKIE, ADMIN_REFRESH_COOKIE):
            if name in request.COOKIES:
                response.delete_cookie(name, path="/", samesite="Lax")


def browser_cookie_middleware(get_response):
    """Protect production cookie names and retire their unprefixed predecessors."""
    def middleware(request):
        if not settings.SESSION_COOKIE_SECURE:
            return get_response(request)
        _require_exact_cookie_names(request)
        response = get_response(request)
        if cookie_name(ACCESS_COOKIE) in response.cookies:
            retire_legacy_jwts(request, response)
        for name in ("sessionid", "csrftoken"):
            if cookie_name(name) in response.cookies and name in request.COOKIES:
                response.delete_cookie(name, path="/", samesite="Lax")
        return response

    return middleware


def _cookie_kwargs() -> dict:
    """Shared kwargs for all auth cookies: httpOnly, Secure in prod, SameSite=Lax."""
    return {
        "httponly": True,
        "samesite": "Lax",
        "secure": settings.SESSION_COOKIE_SECURE,
        "path": "/",
    }


def set_auth_cookies(
    request,
    response,
    *,
    access: str,
    refresh: str,
    access_cookie: str = ACCESS_COOKIE,
    refresh_cookie: str = REFRESH_COOKIE,
) -> None:
    jwt_settings = settings.SIMPLE_JWT
    access_max_age = int(jwt_settings.get("ACCESS_TOKEN_LIFETIME", timedelta(minutes=60)).total_seconds())
    refresh_max_age = int(jwt_settings.get("REFRESH_TOKEN_LIFETIME", timedelta(days=7)).total_seconds())
    kw = _cookie_kwargs()
    response.set_cookie(cookie_name(access_cookie), access, max_age=access_max_age, **kw)
    response.set_cookie(cookie_name(refresh_cookie), refresh, max_age=refresh_max_age, **kw)
    get_token(request)  # CsrfViewMiddleware sets the cookie


def clear_auth_cookies(
    response,
    access_cookie: str = ACCESS_COOKIE,
    refresh_cookie: str = REFRESH_COOKIE,
) -> None:
    response.delete_cookie(cookie_name(access_cookie), path="/", samesite="Lax")
    response.delete_cookie(cookie_name(refresh_cookie), path="/", samesite="Lax")


def set_oauth_binding_cookie(response, binding: str, *, max_age: int) -> None:
    """Bind the browser; SameSite=Lax allows the provider's top-level GET redirect."""
    # shortcut: pending callbacks share one slot; use per-state cookies for parallel initiation.
    kwargs = _cookie_kwargs()
    if not settings.SESSION_COOKIE_SECURE:
        kwargs["path"] = OAUTH_BINDING_PATH
    response.set_cookie(cookie_name(OAUTH_BINDING_COOKIE), binding, max_age=max_age, **kwargs)
    if settings.SESSION_COOKIE_SECURE:
        # The old callback-only cookie isn't sent on initiation. Never clear the
        # active slot in a callback response, which could race a newer attempt.
        response.delete_cookie(OAUTH_BINDING_COOKIE, path=OAUTH_BINDING_PATH, samesite="Lax")


def oauth_exchange_cookie_name(code: str) -> str:
    # Django signs with the cookie name as salt. Separate short-lived
    # cookies let overlapping callbacks finish without replacing each other.
    return cookie_name(f"openzev_oauth_exchange_{hash_secret(code)}")


def set_oauth_exchange_cookie(response, code: str, *, max_age: int) -> None:
    kwargs = _cookie_kwargs()
    if not settings.SESSION_COOKIE_SECURE:
        kwargs["path"] = "/api/v1/auth/oauth/token-exchange/"
    response.set_signed_cookie(oauth_exchange_cookie_name(code), "1", max_age=max_age, **kwargs)
