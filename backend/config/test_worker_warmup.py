"""Workers must not pay for loading the app on their first request."""

import json
import os
import runpy
import secrets
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase

BACKEND = Path(__file__).resolve().parents[1]


class WorkerWarmupTests(SimpleTestCase):
    def test_gunicorn_loads_the_app_in_the_master(self):
        config = runpy.run_path(str(BACKEND / "gunicorn.conf.py"))

        self.assertIs(config["preload_app"], True)

    def test_wsgi_import_loads_views_and_stays_fork_safe(self):
        """A fresh interpreter, as gunicorn's master: importing the WSGI module
        loads the URLconf, its views and the SDAT schemas, but leaves no database
        connection open and starts no thread, which forked workers would otherwise
        share."""
        env = os.environ.copy()
        env.update(
            DJANGO_SETTINGS_MODULE="config.settings",
            DEBUG="False",
            SECRET_KEY=secrets.token_urlsafe(50),
            JWT_SIGNING_KEY=secrets.token_urlsafe(50),
            DATABASE_URL="postgresql://test:test@unused/test",
        )
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import json, sys, threading, config.wsgi; "
                "from django.conf import settings; from django.db import connections; "
                "from metering.importers.sdat_schema import E66_SCHEMAS; "
                "print(json.dumps({"
                "'urlconf': settings.ROOT_URLCONF in sys.modules, "
                "'views': 'invoices.views' in sys.modules, "
                "'schemas': [s._schema is not None for s in E66_SCHEMAS.values()], "
                "'db': [c.alias for c in connections.all() if c.connection is not None], "
                "'threads': threading.active_count()}))",
            ],
            cwd=BACKEND,
            env=env,
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        )

        self.assertEqual(
            json.loads(result.stdout.strip().splitlines()[-1]),
            {"urlconf": True, "views": True, "schemas": [True, True], "db": [], "threads": 1},
        )
