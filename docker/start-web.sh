#!/bin/bash
set -e

python manage.py migrate

# The fullstack image keeps its no-argument /start-fullstack.sh entry point.
# The split backend and dev stack supply their web command as arguments.
if (( $# == 0 )); then
  gunicorn config.wsgi:application --config /app/gunicorn.conf.py --bind 127.0.0.1:8000 &
  if [[ ${RUN_CELERY_IN_APP:-0} == 1 ]]; then
    celery -A config --quiet worker &
  fi
  set -- nginx -g 'daemon off;'
fi

# Match the explicit opt-in in Django. Keep the normal web process as PID 1
# when disabled. Worker, beat and standalone exporter commands bypass this file.
case "${METRICS_ENABLED,,}" in
  1|true|yes|on) ;;
  *) exec "$@" ;;
esac

# Keep the same foreground service as the disabled case. A failed exporter
# must not bring down the site. Forward shutdown to all remaining children.
shutdown() {
  trap '' TERM INT
  local pid
  for pid in $(jobs -pr); do
    kill -TERM "$pid" 2>/dev/null || true
  done
  wait
}
trap shutdown EXIT
trap 'exit 0' TERM INT
python manage.py run_metrics_server &
"$@" &
wait "$!"
