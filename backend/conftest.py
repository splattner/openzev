"""Session database setup, test isolation and common factory fixtures."""

from __future__ import annotations

import sqlite3
from contextlib import closing, ExitStack
from uuid import NAMESPACE_URL, uuid5

import pytest
from django.db import connection
from django.test import override_settings
from rest_framework.test import APIClient
from testing import factories
from testing.helpers import authenticate
from testing.migrations import migrate_template


@pytest.fixture(scope="session")
def django_db_modify_db_settings(
    request, django_db_blocker, django_db_keepdb, django_db_use_migrations,
    worker_id, _database_prefix, tmp_path_factory,
):
    """Only workers requesting a database participate in template creation."""
    test = connection.settings_dict["TEST"]
    if django_db_keepdb or not django_db_use_migrations or test["NAME"] or test.get("TEMPLATE"):
        request.getfixturevalue("django_db_modify_db_settings_parallel_suffix")
        return

    if connection.vendor == "postgresql":
        # Separate run names also isolate simultaneous serial invocations.
        if worker_id != "master":
            test["TEMPLATE"] = request.getfixturevalue("_postgres_template")
        test["NAME"] = f"{_database_prefix}_{worker_id}"
    elif connection.vendor == "sqlite" and worker_id != "master":
        with django_db_blocker.unblock():
            _prepare_sqlite(tmp_path_factory.getbasetemp().parent / "template.sqlite3")
    else:
        request.getfixturevalue("django_db_modify_db_settings_parallel_suffix")


@pytest.fixture(scope="session")
def _database_prefix(testrun_uid):
    # Keep arbitrary --testrunuid values within PostgreSQL's identifier limit.
    return f"test_openzev_{uuid5(NAMESPACE_URL, testrun_uid).hex}"


@pytest.fixture(scope="session")
def _postgres_template(django_db_blocker, _database_prefix):
    name = f"{_database_prefix}_template"
    with ExitStack() as stack:
        with django_db_blocker.unblock():
            admin = stack.enter_context(connection._nodb_cursor())
            # Lock 1 serializes arrival and departure. Workers share lock 2
            # while using the template, so their copies can be made in parallel.
            admin.execute("SELECT pg_advisory_lock(hashtext(%s), 1)", [name])
            admin.execute("SELECT pg_try_advisory_lock(hashtext(%s), 2)", [name])
            if admin.fetchone()[0]:
                migrate_template(name)
                admin.execute("SELECT pg_advisory_unlock(hashtext(%s), 2)", [name])
            admin.execute("SELECT pg_advisory_lock_shared(hashtext(%s), 2)", [name])
            admin.execute("SELECT pg_advisory_unlock(hashtext(%s), 1)", [name])

        yield name

        admin.execute("SELECT pg_advisory_lock(hashtext(%s), 1)", [name])
        admin.execute("SELECT pg_advisory_unlock_shared(hashtext(%s), 2)", [name])
        admin.execute("SELECT pg_try_advisory_lock(hashtext(%s), 2)", [name])
        if admin.fetchone()[0]:
            admin.execute(f"DROP DATABASE {connection.ops.quote_name(name)}")


def _prepare_sqlite(path):
    # Keep Django's shared-memory name through setup so close() preserves the
    # migrated connection and other threads see the same rows.
    name = connection.creation._get_test_db_name()
    connection.settings_dict["NAME"] = name
    with closing(sqlite3.connect(path.with_suffix(".lock"), timeout=180)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        if not path.exists():
            migrate_template(name)
            pending = path.with_suffix(".pending")
            with closing(sqlite3.connect(pending)) as target:
                connection.connection.backup(target)
            pending.replace(path)
            return

    connection.ensure_connection()
    with closing(sqlite3.connect(path)) as source:
        source.backup(connection.connection)


@pytest.fixture(autouse=True, scope="session")
def _isolated_media(tmp_path_factory):
    """Redirect MEDIA_ROOT to a temporary directory for the entire test run.

    Prevents tests that call ``FileField.save()`` from writing into the
    project's ``media/`` directory.  The directory is removed after all tests
    finish.  ``override_settings`` (rather than direct assignment) fires the
    ``setting_changed`` signal so cached storage locations are reset.
    """
    tmp = tmp_path_factory.mktemp("media")
    with override_settings(MEDIA_ROOT=str(tmp)):
        yield


@pytest.fixture(autouse=True)
def _no_broker_calls(monkeypatch):
    """Keep ``.delay()`` from reaching a real broker.

    There is no broker in CI, so a view that queues work would otherwise spend
    the connection retry budget before failing — minutes of test time, and a
    failure that says nothing about the code under test. Tests that care
    whether something was queued patch the task themselves, and that patch
    nests inside this one.
    """
    from invoices.tasks import generate_credit_pdf_task, generate_invoice_pdf_task
    from exports.tasks import run_export_job
    from backups.tasks import run_backup_job, run_restore_job, run_verify_job

    monkeypatch.setattr(generate_invoice_pdf_task, "delay", lambda *args, **kwargs: None)
    monkeypatch.setattr(generate_credit_pdf_task, "delay", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_export_job, "delay", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_backup_job, "delay", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_restore_job, "delay", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_verify_job, "delay", lambda *args, **kwargs: None)


@pytest.fixture
def api_client() -> APIClient:
    """An unauthenticated DRF test client."""
    return APIClient()


@pytest.fixture
def admin_user(db):
    return factories.AdminFactory()


@pytest.fixture
def owner_user(db):
    return factories.OwnerFactory()


@pytest.fixture
def participant_user(db):
    return factories.ParticipantUserFactory()


@pytest.fixture
def zev(db, owner_user):
    return factories.ZevFactory(owner=owner_user)


@pytest.fixture
def participant(db, zev):
    return factories.ParticipantFactory(zev=zev)


@pytest.fixture
def admin_client(db, admin_user) -> APIClient:
    client = APIClient()
    authenticate(client, admin_user)
    return client


@pytest.fixture
def owner_client(db, owner_user) -> APIClient:
    client = APIClient()
    authenticate(client, owner_user)
    return client


@pytest.fixture
def participant_client(db, participant_user) -> APIClient:
    client = APIClient()
    authenticate(client, participant_user)
    return client
