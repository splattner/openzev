"""A failed migration test must leave the next test a working database."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

from django.db import connection, connections
from django.db.utils import ConnectionHandler
from django.test import TransactionTestCase

from accounts.models import User
from testing.helpers import make_user
from testing.migrations import MigrationTestCase, database_copy, migrate_template, migration_database


class MigrationDatabaseTests(TransactionTestCase):
    def test_sqlite_copy_preserves_rows_and_isolates_writes(self):
        # Django uses shared-cache memory databases. A second connection
        # using the same name would silently change the original database.
        databases = ConnectionHandler({
            "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": "file:probe?mode=memory&cache=shared"},
        })
        worker = databases["default"]
        worker.ensure_connection()
        self.addCleanup(worker.connection.close)
        with worker.cursor() as cursor:
            cursor.execute("CREATE TABLE probe (id integer PRIMARY KEY)")
            cursor.execute("INSERT INTO probe VALUES (1)")
            with database_copy(worker) as temporary, temporary.cursor() as copied:
                copied.execute("SELECT id FROM probe")
                self.assertEqual(copied.fetchall(), [(1,)])
                copied.execute("DELETE FROM probe")
            cursor.execute("SELECT id FROM probe")
            self.assertEqual(cursor.fetchall(), [(1,)])

    def test_committed_schema_changes_are_discarded_on_failure(self):
        with self.assertRaisesMessage(RuntimeError, "interrupted migration"):
            with migration_database():
                with connection.cursor() as cursor:
                    cursor.execute("CREATE TABLE migration_probe (id integer PRIMARY KEY)")
                self.assertIn("migration_probe", connection.introspection.table_names())
                raise RuntimeError("interrupted migration")

        self.assertNotIn("migration_probe", connection.introspection.table_names())

    def test_failed_subclass_setup_restores_the_worker_and_drops_the_copy(self):
        worker = connections["default"]

        class BrokenSetup(MigrationTestCase):
            def setUp(self):
                super().setUp()
                self.clone_name = connection.settings_dict["NAME"]
                with connection.cursor() as cursor:
                    cursor.execute("CREATE TABLE setup_probe (id integer PRIMARY KEY)")
                raise RuntimeError("failed after creating table")

            def runTest(self):
                self.fail("setUp should have failed")

        case = BrokenSetup()
        result = case.run()
        self.assertEqual(len(result.errors), 1)
        self.assertIn("RuntimeError: failed after creating table", result.errors[0][1])
        self.assertIs(connections["default"], worker)
        self.assertNotIn("setup_probe", connection.introspection.table_names())
        if connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", [case.clone_name])
                self.assertIsNone(cursor.fetchone())
        self.assertIsNotNone(make_user("after-setup-failure").pk)


class WorkerDatabaseTests(TransactionTestCase):
    def test_another_thread_sees_the_worker_schema_and_rows(self):
        user = make_user("thread-probe")

        def read_username():
            try:
                return User.objects.get(pk=user.pk).username
            finally:
                if connection.vendor == "sqlite":
                    connection.connection.close()
                else:
                    connection.close()

        with ThreadPoolExecutor(max_workers=1) as pool:
            self.assertEqual(pool.submit(read_username).result(), user.username)

    def test_failed_template_creation_does_not_destroy_the_worker(self):
        creation = connection.creation
        with (
            patch.object(creation, "create_test_db", side_effect=RuntimeError("creation failed")),
            patch.object(creation, "destroy_test_db") as destroy,
            self.assertRaisesMessage(RuntimeError, "creation failed"),
        ):
            migrate_template("test_never_created")
        destroy.assert_not_called()

    def test_failed_template_migration_leaves_no_partial_copy(self):
        original = connection.settings_dict["NAME"]
        name = f"test_openzev_{uuid4().hex}_template"
        if connection.vendor == "sqlite":
            name = f"file:{name}?mode=memory&cache=shared"
        with patch("django.core.management.call_command", side_effect=RuntimeError("failed migration")):
            with self.assertRaisesMessage(RuntimeError, "failed migration"):
                migrate_template(name)
        self.assertEqual(connection.settings_dict["NAME"], original)
        if connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", [name])
                self.assertIsNone(cursor.fetchone())
        self.assertIsNotNone(make_user("after-template-failure").pk)
