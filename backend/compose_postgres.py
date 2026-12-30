"""Role setup and schema migration for the dedicated Compose PostgreSQL cluster."""
import argparse
from contextlib import closing
import os
from pathlib import Path
import re

import psycopg2
from psycopg2 import sql
from psycopg2.extensions import encrypt_password

SECRETS = Path("/run/secrets")
ROLES = ("openzev_migrate", "openzev_runtime")
SETUP_LOCK = 746310743802


def password(name):
    try:
        value = (SECRETS / name).read_bytes().removesuffix(b"\n")
    except OSError:
        raise ValueError(f"Cannot read the {name} Compose secret.") from None
    if not re.fullmatch(rb"[0-9a-f]{64}", value):
        raise ValueError(f"Generate {name} with openssl rand -hex 32.")
    return value.decode("ascii")


def connect(role, secret):
    try:
        return psycopg2.connect(
            host="db", dbname="openzev", user=role, password=secret,
            connect_timeout=10, require_auth="scram-sha-256", options="-c search_path=pg_catalog",
        )
    except psycopg2.OperationalError as error:
        # Only report known diagnostics. Never echo an arbitrary server response.
        if error.pgcode == "28P01" or "password authentication failed" in str(error):
            raise SystemExit(
                f"Cannot authenticate {role} on db. Check stored passwords. "
                "For a first upgrade follow the existing-volume adoption guide."
            ) from None
        raise SystemExit(
            f"Cannot connect to db as {role}. Check DNS, readiness, connection limits, "
            "the openzev database and SCRAM support. See the PostgreSQL logs."
        ) from None


def check_dedicated_cluster(cursor):
    """Refuse non-stock clusters before changing cluster-wide access."""
    cursor.execute("""
        SELECT 'role' FROM pg_roles WHERE rolname !~ '^pg_' AND rolname <> 'openzev'
        UNION ALL SELECT 'database' FROM pg_database
            WHERE datname NOT IN ('openzev', 'postgres', 'template0', 'template1')
        UNION ALL SELECT 'schema' FROM pg_namespace
            WHERE nspname !~ '^pg_' AND nspname NOT IN ('public', 'information_schema')
        UNION ALL SELECT 'function' FROM pg_proc WHERE pronamespace = 'public'::regnamespace
        UNION ALL SELECT 'extension' FROM pg_extension WHERE extname <> 'plpgsql'
        UNION ALL SELECT 'event trigger' FROM pg_event_trigger
        UNION ALL SELECT 'type' FROM pg_type
            WHERE typnamespace = 'public'::regnamespace AND typrelid = 0 AND typelem = 0
        UNION ALL SELECT 'default privileges' FROM pg_default_acl
        UNION ALL SELECT 'PUBLIC grant on ' || c.relname FROM pg_class c, aclexplode(c.relacl) acl
            WHERE c.relnamespace = 'public'::regnamespace AND acl.grantee = 0
        UNION ALL SELECT 'PUBLIC column grant on ' || c.relname
            FROM pg_class c JOIN pg_attribute a ON a.attrelid = c.oid, aclexplode(a.attacl) acl
            WHERE c.relnamespace = 'public'::regnamespace AND acl.grantee = 0
        UNION ALL SELECT 'relation' FROM pg_class c WHERE relnamespace = 'public'::regnamespace
            AND relkind NOT IN ('r', 'p', 'i', 'I')
            AND NOT (relkind = 'S' AND relowner = 'openzev'::regrole AND EXISTS (
                SELECT FROM pg_depend WHERE classid = 'pg_class'::regclass AND objid = c.oid
                    AND refclassid = 'pg_class'::regclass AND deptype IN ('a', 'i')
            ))
        LIMIT 1
    """)
    if unexpected := cursor.fetchone():
        raise SystemExit(f"Unexpected {unexpected[0]} in the cluster. Have a DBA review it before setup.")


def provision(cursor, action, passwords):
    cursor.execute("SELECT pg_try_advisory_xact_lock(%s)", [SETUP_LOCK])
    if not cursor.fetchone()[0]:
        raise SystemExit("Another database setup or migration job is running.")
    cursor.execute("""
        SELECT rolname, CASE
            WHEN rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls OR NOT rolcanlogin
                THEN 'unexpected role attributes'
            WHEN EXISTS (SELECT FROM pg_auth_members WHERE member = r.oid) THEN 'unexpected role membership'
            WHEN has_database_privilege(r.oid, 'openzev', 'CREATE,TEMPORARY') THEN 'unexpected database privileges'
            WHEN rolname = 'openzev_runtime' AND has_schema_privilege(r.oid, 'public', 'CREATE')
                THEN 'unexpected schema CREATE privilege'
        END
        FROM pg_roles r WHERE rolname IN %s
    """, [ROLES])
    existing = dict(cursor.fetchall())
    if existing:
        for role in ROLES:
            if problem := existing.get(role, "missing role"):
                raise SystemExit(f"{role}: {problem}. Review the cluster before continuing.")

    cursor.execute("""
        SELECT relname, pg_get_userbyid(relowner) FROM pg_class
        WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r', 'p')
    """)
    tables = dict(cursor.fetchall())
    if action == "adopt":
        if existing or "django_migrations" not in tables or set(tables.values()) != {"openzev"}:
            raise SystemExit("Adoption requires a stock legacy openZEV database and unused role names.")
    elif tables and (not existing or set(tables.values()) != {"openzev_migrate"}):
        raise SystemExit("Unexpected public table ownership. Follow the existing-volume adoption guide.")
    if action == "rotate" and not existing:
        raise SystemExit("No existing Compose roles to rotate.")

    if existing and action != "rotate":
        return
    if not existing:
        check_dedicated_cluster(cursor)

    for role in ROLES:
        # Keep plaintext out of PostgreSQL statements and logs.
        verifier = encrypt_password(passwords[role], role, cursor, "scram-sha-256")
        if not existing:
            cursor.execute(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(role)))
        cursor.execute(sql.SQL("ALTER ROLE {} PASSWORD %s").format(sql.Identifier(role)), [verifier])

    if existing:
        return

    cursor.execute("""
        REVOKE CONNECT ON DATABASE postgres, template1 FROM PUBLIC;
        REVOKE ALL ON DATABASE openzev FROM PUBLIC;
        GRANT CONNECT ON DATABASE openzev TO openzev_migrate, openzev_runtime;
        REVOKE ALL ON SCHEMA public FROM PUBLIC;
        GRANT USAGE ON SCHEMA public TO openzev_migrate, openzev_runtime;
        GRANT CREATE ON SCHEMA public TO openzev_migrate;
    """)
    # ALTER TABLE transfers its indexes and owned sequences too. REASSIGN
    # OWNED would also transfer the database and unrelated shared objects.
    for table in tables:
        cursor.execute(sql.SQL("ALTER TABLE public.{} OWNER TO openzev_migrate").format(sql.Identifier(table)))


def bootstrap(action):
    try:
        secrets = {role: password(role) for role in ("openzev", *ROLES)}
    except ValueError as error:
        raise SystemExit(str(error)) from None
    if len(set(secrets.values())) != len(secrets):
        raise SystemExit("Use three distinct PostgreSQL secrets.")
    if action == "check":
        return
    with closing(connect("openzev", secrets["openzev"])) as db, db, db.cursor() as cursor:
        provision(cursor, action, secrets)
    for role in ROLES:
        connect(role, secrets[role]).close()


def grant_runtime():
    """Refresh grants after successful migrations, including on renamed or new tables."""
    from django.apps import apps
    from django.db import connection, transaction
    from django.db.models import AutoField

    from backups.registry import backed_up_labels

    restored = backed_up_labels()
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("GRANT SELECT ON public.django_migrations TO openzev_runtime")
        for model in apps.get_models(include_auto_created=True):
            meta = model._meta
            if not meta.managed or meta.proxy:
                continue
            table = connection.ops.quote_name(meta.db_table)
            cursor.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON public.{table} TO openzev_runtime")
            if isinstance(meta.pk, AutoField):
                cursor.execute("SELECT pg_get_serial_sequence(%s, %s)", [f"public.{table}", meta.pk.column])
                sequence, = cursor.fetchone()
                if sequence is None:
                    raise SystemExit(f"Missing sequence for {meta.label}.{meta.pk.column}.")
                # PostgreSQL returns an already qualified and quoted identifier.
                # Both restore modes use setval() to reconcile archived keys.
                cursor.execute(f"GRANT USAGE ON SEQUENCE {sequence} TO openzev_runtime")
                if meta.label in restored:
                    cursor.execute(f"GRANT UPDATE ON SEQUENCE {sequence} TO openzev_runtime")
                else:
                    cursor.execute(f"REVOKE UPDATE ON SEQUENCE {sequence} FROM openzev_runtime")


def migrate():
    import django
    from django.core.management import call_command
    from django.db import connection

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()
    with connection.cursor() as cursor:
        cursor.execute("SELECT current_user, pg_try_advisory_lock(%s)", [SETUP_LOCK])
        if cursor.fetchone() != ("openzev_migrate", True):
            raise SystemExit("Expected a single migration job running as openzev_migrate.")
    try:
        call_command("migrate", interactive=False, skip_checks=False)
        grant_runtime()
    finally:
        connection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "bootstrap", "adopt", "rotate", "migrate"))
    action = parser.parse_args().action
    if action == "migrate":
        migrate()
    else:
        bootstrap(action)
