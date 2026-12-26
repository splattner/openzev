"""Migrate database templates and isolate tests that change the schema."""

from contextlib import contextmanager
from unittest.mock import patch

from django.db import DEFAULT_DB_ALIAS, connection, connections
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


def migrate_template(name):
    """Apply migrations once, discarding a partially migrated database on failure."""
    settings = connection.settings_dict
    original = settings["NAME"]
    with patch.dict(settings["TEST"], NAME=name):
        try:
            connection.creation.create_test_db(verbosity=0, autoclobber=True)
        except BaseException:
            # Django changes NAME after creating the database, before migrating.
            if settings["NAME"] == name:
                connection.creation.destroy_test_db(original, verbosity=0)
            raise
        finally:
            # PostgreSQL needs a disconnected template. Django keeps SQLite memory databases open.
            connection.close()
            settings["NAME"] = original


@contextmanager
def database_copy(worker):
    """Yield a disposable copy of the worker database."""
    temporary = worker.copy()
    if worker.vendor == "sqlite":
        temporary.settings_dict["NAME"] = ":memory:"
        worker.ensure_connection()
        temporary.ensure_connection()
        try:
            worker.connection.backup(temporary.connection)
            yield temporary
        finally:
            # Django's close() deliberately keeps in-memory databases alive.
            temporary.connection.close()
    elif worker.vendor == "postgresql":
        temporary.settings_dict.update(worker.creation.get_test_db_clone_settings("migration"))
        worker.creation.clone_test_db(suffix="migration", verbosity=0)
        try:
            yield temporary
        finally:
            temporary.creation.destroy_test_db(verbosity=0)
    else:
        raise NotImplementedError(f"Migration tests cannot copy a {worker.vendor} database")


@contextmanager
def migration_database():
    """Route historical models and migration code to the same disposable database."""
    worker = connections[DEFAULT_DB_ALIAS]
    with database_copy(worker) as temporary:
        connections[DEFAULT_DB_ALIAS] = temporary
        try:
            yield
        finally:
            connections[DEFAULT_DB_ALIAS] = worker


class MigrationTestCase(TransactionTestCase):
    """Run each migration test on a disposable copy in the current thread."""

    def setUp(self):
        super().setUp()
        self.enterContext(migration_database())

    def migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps

    def migrate_to_latest(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
