#!/usr/bin/env sh
set -eu

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)

if [ "${1:-}" = "--help" ]; then
    cat <<'EOF'
Usage: scripts/start-demo-environment.sh

Starts this checkout's demo project and seeds the reusable demo dataset.
Previous demos under other project names are left intact. Stop those first
to free port 8080. For real data follow the existing-volume upgrade guide.

Environment variables:
  COMPOSE_CMD  Override compose command, e.g. "docker compose" or "docker-compose"
  DOCKER_HOST  Optional container socket override (useful with Podman)

Examples:
  scripts/start-demo-environment.sh
  DOCKER_HOST=unix:///run/user/1000/podman/podman.sock scripts/start-demo-environment.sh
EOF
    exit 0
fi

if [ -n "${COMPOSE_CMD:-}" ]; then
    COMPOSE_CMD_RESOLVED=$COMPOSE_CMD
elif command -v docker >/dev/null 2>&1; then
    COMPOSE_CMD_RESOLVED="docker compose"
elif command -v docker-compose >/dev/null 2>&1; then
    COMPOSE_CMD_RESOLVED="docker-compose"
else
    echo "No compose command found. Install 'docker compose' or 'docker-compose', or set COMPOSE_CMD." >&2
    exit 1
fi

echo "Using compose command: $COMPOSE_CMD_RESOLVED"
# The demo needs dev defaults: refuse a production .env rather than seeding it.
if [ ! -f "$ROOT_DIR/backend/.env" ]; then
    echo "Creating backend/.env from backend/.env.example (development defaults)..."
    # Keep the demo authenticator working across restarts. Never rotate an
    # existing installation's key, or print it alongside the demo password.
    (
        umask 077
        set -C
        key=$(dd if=/dev/urandom bs=32 count=1 2>/dev/null | base64 | tr '/+' '_-')
        [ "${#key}" -eq 44 ] || exit 1
        {
            cat "$ROOT_DIR/backend/.env.example"
            printf '\nMFA_ENCRYPTION_KEYS=%s\n' "$key"
        } > "$ROOT_DIR/backend/.env"
    )
elif grep -Eqi '^[[:space:]]*(export[[:space:]]+)?DEBUG[[:space:]]*=[[:space:]]*["'"'"']?(false|0|no|off)["'"'"']?[[:space:]]*(#.*)?$' "$ROOT_DIR/backend/.env"; then
    echo "Refusing: backend/.env has DEBUG=False (production). The demo stack needs" >&2
    echo "development defaults — back up and remove backend/.env, or set DEBUG=True." >&2
    exit 1
fi
# The demo uses nginx. Leave the separate Vite stack's origin unchanged.
COMPOSE_CMD_RESOLVED="$COMPOSE_CMD_RESOLVED -f docker-compose.yml -f scripts/demo-origin.yml"
echo "Starting openZEV demo stack..."
(cd "$ROOT_DIR" && sh -lc "$COMPOSE_CMD_RESOLVED up -d --build")

# Keep the project and credentials together across runs, separate from
# production and from demo volumes created by other checkouts on this host.
secrets="$ROOT_DIR/.db-secrets-demo"
if [ ! -e "$secrets" ]; then
    (
        umask 077
        stage=$(mktemp -d "$ROOT_DIR/.db-secrets-demo.XXXXXXXX")
        trap 'exit 1' HUP INT TERM
        trap 'rm -f "$stage"/openzev* "$stage/compose.env"; rmdir "$stage"' EXIT
        for role in openzev openzev_migrate openzev_runtime; do
            openssl rand -hex 32 > "$stage/$role"
            chmod 0444 "$stage/$role"
        done
        suffix=$(openssl rand -hex 6)
        printf 'COMPOSE_PROJECT_NAME=openzev-demo-%s\nOPENZEV_DB_SECRETS_DIR=.db-secrets-demo\n' "$suffix" > "$stage/compose.env"
        mv "$stage" "$secrets"
        trap - EXIT
    )
fi
for file in compose.env openzev openzev_migrate openzev_runtime; do
    if [ ! -s "$secrets/$file" ]; then
        echo "Missing demo file $file. Restore the saved .db-secrets-demo directory before restarting." >&2
        exit 1
    fi
done
cd "$ROOT_DIR"
unset COMPOSE_PROJECT_NAME OPENZEV_DB_SECRETS_DIR
project=$(sed -n 's/^COMPOSE_PROJECT_NAME=//p' "$secrets/compose.env")
if ! printf '%s\n' "$project" | grep -Eq '^openzev-demo-[0-9a-f]{12}$'; then
    echo "Invalid demo project name in .db-secrets-demo/compose.env" >&2
    exit 1
fi
demo_compose() {
    # Preserve COMPOSE_CMD overrides without sourcing a login profile.
    sh -c "$COMPOSE_CMD_RESOLVED \"\$@\"" sh -p "$project" \
        --env-file .db-secrets-demo/compose.env -f docker-compose.yml -f docker/compose.demo.yml "$@"
}
echo "Starting openZEV demo stack and waiting for the backend health check..."
demo_compose up -d --build --wait

echo "Seeding demo data..."
demo_compose exec -T backend python manage.py seed_demo

echo
echo "openZEV demo environment is ready."
echo "Frontend: http://localhost:8080"
echo "Backend API: http://localhost:8080/api/v1"
