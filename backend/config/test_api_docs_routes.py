import importlib
import os
import secrets
import subprocess
import sys

import pytest
from django.conf import settings
from django.test import Client, override_settings
from django.urls import clear_url_caches

from config import urls


@pytest.mark.parametrize(("enabled", "page_status"), [(False, 404), (True, 200)])
def test_doc_pages_follow_the_setting_and_the_schema_does_not(enabled, page_status):
    try:
        with override_settings(API_DOCS_ENABLED=enabled):
            # The URLconf reads the setting at import. secure=True avoids the HTTPS redirect.
            importlib.reload(urls)
            clear_url_caches()
            anonymous = Client()

            for page in ("/api/docs/", "/api/redoc/"):
                assert anonymous.get(page, secure=True).status_code == page_status, page

            schema = anonymous.get("/api/schema/?format=json", secure=True)
            assert schema.status_code == 200
            assert "/api/v1/zev/zevs/" in schema.json()["paths"]
    finally:
        importlib.reload(urls)
        clear_url_caches()


@pytest.mark.parametrize(
    ("debug", "api_docs", "expected"), [("False", None, "False"), ("True", None, "True"), ("False", "True", "True")],
)
def test_doc_pages_are_off_in_production_unless_enabled(debug, api_docs, expected):
    env = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT") if key in os.environ}
    env.update(
        DEBUG=debug, SECRET_KEY=secrets.token_urlsafe(50), JWT_SIGNING_KEY=secrets.token_urlsafe(50),
        DATABASE_URL="postgres://db/test",
    )
    if api_docs is not None:
        env["API_DOCS_ENABLED"] = api_docs

    # Ignore the checkout's .env.
    result = subprocess.run(
        [
            sys.executable, "-c",
            "import environ; environ.Env.read_env = lambda *a, **kw: None; "
            "from config import settings; print(repr(settings.API_DOCS_ENABLED))",
        ],
        cwd=settings.BASE_DIR, env=env, capture_output=True, text=True, timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == expected
