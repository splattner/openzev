"""Exercise the production role split on disposable PostgreSQL image containers."""
from base64 import urlsafe_b64encode
from contextlib import ExitStack
import json
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile
import time


def check_release_compose(docker, project, directory, environment):
    """A failed setup must keep every workload down until the operator corrects it."""
    root = directory / "release"
    root.mkdir()
    shutil.copy(Path(__file__).resolve().parents[1] / "deploy/docker-compose.yml", root)
    environment = {**environment, "CREDENTIAL_ENCRYPTION_KEYS": urlsafe_b64encode(secrets.token_bytes(32)).decode()}
    (root / ".env").write_text("".join(f"{k}={v}\n" for k, v in environment.items() if k != "DATABASE_URL"))
    # Use only locally built images, no published ports, and a short probe interval.
    (root / "override.yml").write_text("""services:
  app:
    image: openzev-smoke-fullstack
    ports: !reset []
    healthcheck:
      interval: 3s
  bootstrap:
    image: openzev-smoke-fullstack
  migrate:
    image: openzev-smoke-fullstack
  worker:
    image: openzev-smoke-fullstack
    command: celery -A config --quiet worker --concurrency=1
  beat:
    image: openzev-smoke-fullstack
""")
    compose = ["compose", "-p", f"{project}-release", "-f", str(root / "docker-compose.yml"),
               "-f", str(root / "override.yml")]
    folder = root / ".db-secrets"
    folder.mkdir(mode=0o700)
    for role in ("openzev", "openzev_migrate"):
        shutil.copy(directory / role, folder / role)
    runtime = folder / "openzev_runtime"
    shutil.copy(directory / "openzev_migrate", runtime)
    up = [*compose, "up", "-d", "--pull", "never"]
    # Verify that this Compose plugin actually applied the !reset override.
    config = json.loads(docker(*compose, "config", "--format", "json"))
    assert not config["services"]["app"].get("ports"), "Compose did not reset published ports"
    try:
        failed = subprocess.run(["docker", *up], capture_output=True, timeout=90)
        setup_log = subprocess.check_output(["docker", *compose, "logs", "bootstrap"],
                                            stderr=subprocess.STDOUT, text=True, timeout=15)
        assert failed.returncode and "distinct" in setup_log, (failed.stderr, setup_log)
        assert set(docker(*compose, "ps", "--services", "--status", "running").split()) <= {"db", "valkey"}
        runtime.unlink()
        shutil.copy(directory / "openzev_runtime", runtime)
        # Follow the OAuth and link upgrade guide while the app is offline.
        # The migration job must also grant the runtime role access to the new schema.
        docker(*compose, "run", "--rm", "migrate")
        for service in ("app", "worker"):
            docker(*compose, "run", "--rm", "--no-deps", service,
                   "python", "manage.py", "rotate_credential_key", "--check-only")
        assert set(docker(*compose, "ps", "--services", "--status", "running").split()) == {"db", "valkey"}
        print("Compose migration and both offline credential checks passed.")
        subprocess.run(["docker", *up, "--wait", "--wait-timeout", "150"],
                       check=True, timeout=180)
        assert set(docker(*compose, "ps", "--services", "--status", "running").split()) == {
            "db", "valkey", "app", "worker", "beat",
        }
        print("Release Compose failure gating, recovery and application health passed.")
    finally:
        docker(*compose, "down", "--volumes", "--timeout", "10")


def prepare_database(cleanup, docker, network, environment, postgres_image):
    directory = Path(cleanup.enter_context(tempfile.TemporaryDirectory()))
    options = check_upgrade(cleanup, docker, network, environment, directory, postgres_image)
    check_encrypted_restore(docker, network, options)
    check_release_compose(docker, network, directory, environment)
    return options


def check_upgrade(cleanup, docker, network, environment, directory, postgres_image):
    admin, owner, runtime = "openzev", "openzev_migrate", "openzev_runtime"
    roles = (admin, owner, runtime)

    def generate(names=roles):
        for role in names:
            path = directory / role
            path.unlink(missing_ok=True)
            path.write_text(secrets.token_hex(32) + "\n")
            path.chmod(0o444)

    def mount(role):
        return ["-v", f"{directory / role}:/run/secrets/{role}:ro"]

    def start(stack, name, db_image):
        docker("run", "-d", "--name", name, "--network", network, "--network-alias", "db",
               *mount(admin), "-e", "POSTGRES_USER=openzev", "-e", "POSTGRES_PASSWORD_FILE=/run/secrets/openzev",
               "-e", "PGDATA=/var/lib/postgresql/data/pgdata", db_image)
        stack.callback(docker, "rm", "-f", "-v", name)
        deadline = time.monotonic() + 60
        while subprocess.run(
            ["docker", "exec", name, "pg_isready", "-h", "127.0.0.1", "-U", admin],
            stdout=subprocess.DEVNULL, timeout=5,
        ).returncode:
            assert time.monotonic() < deadline, "PostgreSQL did not start"
            time.sleep(0.5)

    run = ["run", "--rm", "--network", network]
    image = "openzev-smoke-backend"
    setup = [*run, *mount(admin), *mount(owner), *mount(runtime), image, "python", "compose_postgres.py"]

    def options(role):
        values = {**environment, "OPENZEV_COMPOSE_DB": "true", "DATABASE_URL": f"postgres://{role}@db:5432/openzev"}
        return [*mount(role), *(arg for k, v in values.items() for arg in ("-e", f"{k}={v}"))]

    def expect_refusal(reason, action="bootstrap"):
        result = subprocess.run(["docker", *setup, action], text=True, capture_output=True, timeout=30)
        assert result.returncode != 0 and reason in result.stderr, result.stderr

    def sql(name, statement):
        return docker("exec", name, "psql", "-XAt", "-v", "ON_ERROR_STOP=1", "-U", admin, "-c", statement)

    generate()
    docker(*setup, "check")  # Validate the files before PostgreSQL initializes the volume.
    with ExitStack() as fresh:
        name = f"{network}-fresh"
        start(fresh, name, "postgres:18-alpine")
        sql(name, "CREATE ROLE unrelated")
        expect_refusal("Unexpected role")
        sql(name, "DROP ROLE unrelated")
        docker(*setup, "bootstrap")
        docker(*run, *options(owner), image, "python", "compose_postgres.py", "migrate")
        docker(*run, *options(runtime), image, "python", "manage.py", "migrate", "--check")
        # Leave a real schema change pending in the 18 dump for the release migrator.
        docker(*run, *options(owner), image, "python", "manage.py", "migrate", "notifications", "0001", "--noinput")
        sql(name, "CREATE TABLE preserved (id serial PRIMARY KEY); INSERT INTO preserved DEFAULT VALUES")
        dump = docker("exec", name, "pg_dump", "-U", admin, "--no-owner", "--no-privileges", "openzev")

    name = f"{network}-postgres"
    start(cleanup, name, postgres_image)
    subprocess.run(["docker", "exec", "-i", name, "psql", "-Xq", "-v", "ON_ERROR_STOP=1", "-U", admin],
                   input=dump + "\n", text=True, check=True, timeout=60, stdout=subprocess.DEVNULL)
    expect_refusal("adoption")
    generate()
    expect_refusal("Cannot authenticate openzev")
    new = (directory / admin).read_text()
    subprocess.run(["docker", "exec", "-i", name, "psql", "-X", "-U", admin, "-c", r"\password openzev"],
                   input=new * 2, text=True, check=True, timeout=10)
    sql(name, "CREATE VIEW custom_view AS SELECT id FROM preserved")
    expect_refusal("Unexpected relation", "adopt")
    sql(name, "DROP VIEW custom_view")
    sql(name, "GRANT TRUNCATE ON django_migrations TO PUBLIC")
    expect_refusal("PUBLIC grant", "adopt")
    sql(name, "REVOKE TRUNCATE ON django_migrations FROM PUBLIC")
    sql(name, "ALTER DEFAULT PRIVILEGES GRANT SELECT ON TABLES TO PUBLIC")
    expect_refusal("default privileges", "adopt")
    sql(name, "ALTER DEFAULT PRIVILEGES REVOKE SELECT ON TABLES FROM PUBLIC")
    docker(*setup, "adopt")
    assert sql(name, "SELECT id FROM preserved") == "1"
    assert sql(name, "SELECT pg_get_userbyid(relowner) FROM pg_class WHERE oid='preserved_id_seq'::regclass") == owner
    generate((owner, runtime))
    expect_refusal("Cannot authenticate openzev_migrate")
    docker(*setup, "rotate")
    docker(*setup, "bootstrap")
    sql(name, "GRANT CREATE ON SCHEMA public TO openzev_runtime")
    expect_refusal("unexpected schema CREATE")
    sql(name, "REVOKE CREATE ON SCHEMA public FROM openzev_runtime")
    sql(name, "CREATE ROLE extra; GRANT extra TO openzev_runtime")
    expect_refusal("unexpected role membership")
    sql(name, "REVOKE extra FROM openzev_runtime; DROP ROLE extra")
    docker(*setup, "bootstrap")
    assert sql(name, "SELECT to_regclass('notifications_meteringalertstate') IS NULL") == "t"
    sql(name, "GRANT UPDATE ON SEQUENCE auth_group_id_seq TO openzev_runtime")
    docker(*run, *options(owner), image, "python", "compose_postgres.py", "migrate")
    assert sql(name, "SELECT has_table_privilege('openzev_runtime','notifications_meteringalertstate','INSERT')") == "t"
    assert sql(name, "SELECT has_sequence_privilege('openzev_runtime','auth_group_id_seq','UPDATE')") == "f"
    assert sql(name, "SELECT has_table_privilege('openzev_runtime', 'preserved', 'SELECT')") == "f"
    assert sql(name, """
        SELECT NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls
            OR pg_has_role(oid, 'openzev_migrate', 'MEMBER')
            OR has_schema_privilege(oid, 'public', 'CREATE')
            OR has_database_privilege(oid, 'openzev', 'CREATE,TEMPORARY')
            OR has_table_privilege(oid, 'accounts_user', 'TRUNCATE,TRIGGER,REFERENCES')
            OR has_table_privilege(oid, 'django_migrations', 'INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER,REFERENCES'))
        FROM pg_roles WHERE rolname='openzev_runtime'
    """) == "t"
    print("PostgreSQL 18 dump, adoption, pending migration, rotation and grants passed.")
    return options(runtime)


def check_encrypted_restore(docker, network, options):
    # An explicit id leaves the sequence behind until restore reconciles it.
    key = urlsafe_b64encode(secrets.token_bytes(32)).decode()
    docker("run", "--rm", "--network", network, *options, "-e", f"BACKUP_ENCRYPTION_KEYS={key}",
           "openzev-smoke-backend", "sh", "-ec", """
        python manage.py shell -c "from accounts.models import User; User.objects.create_user(pk=50000, username='before'); from zev.models import Zev; Zev.objects.create(name='Smoke')"
        python manage.py openzev_backup --path /tmp/backups
        python manage.py openzev_backup_verify /tmp/backups/*.zip.enc
        python manage.py openzev_restore --mode instance --force --from /tmp/backups/*.zip.enc
        python manage.py openzev_restore --mode zev --zev Smoke --from /tmp/backups/*.zip.enc --path /tmp/safety
        python manage.py shell -c "from accounts.models import User; assert User.objects.create_user(username='after').pk > User.objects.get(username='before').pk"
    """)
    print("Encrypted instance and community restore as runtime passed.")
