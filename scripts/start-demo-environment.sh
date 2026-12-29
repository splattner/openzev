#!/usr/bin/env sh
set -eu

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)

if [ "${1:-}" = "--help" ]; then
    cat <<'EOF'
Usage: scripts/start-demo-environment.sh

Starts the local demo stack and seeds the reusable demo dataset.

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
COMPOSE_CMD_RESOLVED="$COMPOSE_CMD_RESOLVED -f docker-compose.yml -f docker/compose.demo.yml"
# The demo needs dev defaults: refuse a production .env rather than seeding it.
if [ ! -f "$ROOT_DIR/backend/.env" ]; then
    echo "Creating backend/.env from backend/.env.example (development defaults)..."
    cp "$ROOT_DIR/backend/.env.example" "$ROOT_DIR/backend/.env"
elif grep -Eqi '^[[:space:]]*(export[[:space:]]+)?DEBUG[[:space:]]*=[[:space:]]*["'"'"']?(false|0|no|off)["'"'"']?[[:space:]]*(#.*)?$' "$ROOT_DIR/backend/.env"; then
    echo "Refusing: backend/.env has DEBUG=False (production). The demo stack needs" >&2
    echo "development defaults — back up and remove backend/.env, or set DEBUG=True." >&2
    exit 1
fi
echo "Starting openZEV demo stack..."
(cd "$ROOT_DIR" && sh -lc "$COMPOSE_CMD_RESOLVED up -d --build")

echo "Waiting for database migrations to finish..."
attempts=0
until (cd "$ROOT_DIR" && sh -lc "$COMPOSE_CMD_RESOLVED exec -T backend python manage.py migrate --check >/dev/null 2>&1"); do
    attempts=$((attempts + 1))
    if [ "$attempts" -ge 60 ]; then
        echo "Timed out waiting for migrations to finish; last probe output:" >&2
        (cd "$ROOT_DIR" && sh -lc "$COMPOSE_CMD_RESOLVED exec -T backend python manage.py migrate --check") >&2 || true
        exit 1
    fi
    sleep 2
done

echo "Seeding demo data..."
(cd "$ROOT_DIR" && sh -lc "$COMPOSE_CMD_RESOLVED exec -T backend python manage.py seed_demo")

echo
echo "openZEV demo environment is ready."
echo "Frontend: http://localhost:8080"
echo "Backend API: http://localhost:8080/api/v1"
