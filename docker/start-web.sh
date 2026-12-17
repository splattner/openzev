#!/bin/bash
set -e

# Direct calls to the original web scripts still migrate and run the supplied
# command. Helm wraps the whole worker command, including custom launchers.
workload=false
case ${1:-} in
  --workload) shift; workload=true ;;
  --dispatch)
    shift
    if [[ $1 == web ]]; then
      shift
    elif [[ $1 == celery && $2 == -A && $3 == config && $4 == --quiet && ( $5 == worker || $5 == beat ) ]]; then
      workload=true
    else
      exec "$@"
    fi
    ;;
esac

enabled() {
  case "${1,,}" in
    1|true|yes|on) return 0 ;;
    *) return 1 ;;
  esac
}

# The Helm mount survives writer restarts. Compose gets a private tmpfs
# directory. Never delete files in an operator-supplied path.
directory=""
prepare_metrics() {
  if [[ ${PROMETHEUS_MULTIPROC_DIR:-} == /run/openzev-metrics ]]; then
    directory=$PROMETHEUS_MULTIPROC_DIR
    rm -f "$directory"/{counter,histogram,gauge_mostrecent}_*.db || return 1
  elif enabled "$METRICS_ENABLED" && enabled "$METRICS_WORKLOADS_ENABLED"; then
    directory=$(mktemp -d /dev/shm/openzev-metrics.XXXXXXXX) || return 1
  else
    unset PROMETHEUS_MULTIPROC_DIR
    return 0
  fi
  # Keep the lock across exec. A surviving reader can detect a dead writer.
  exec 9>"$directory/.active" && flock -n 9 || return 1
  export PROMETHEUS_MULTIPROC_DIR="$directory"
}

if ! prepare_metrics 2>/dev/null; then
  echo "Workload metrics unavailable. Check storage permissions and free space." >&2
  exec 9>&-
  unset PROMETHEUS_MULTIPROC_DIR
  directory=""
fi

if $workload; then
  [[ -n $directory && $directory != /run/openzev-metrics ]] || exec "$@"
  reader=(python -m metrics_http)
else
  python manage.py migrate
  reader=(python manage.py run_metrics_server)
fi

if (( $# == 0 )); then
  gunicorn config.wsgi:application --config /app/gunicorn.conf.py --bind 127.0.0.1:8000 &
  if [[ ${RUN_CELERY_IN_APP:-0} == 1 ]]; then
    celery -A config --quiet worker &
  fi
  set -- nginx -g 'daemon off;'
fi

enabled "$METRICS_ENABLED" || exec "$@"

# Keep the same foreground service as the disabled case. A failed exporter
# must not bring down the site. Forward shutdown to all remaining children.
shutdown() {
  trap '' TERM INT
  local pid
  for pid in $(jobs -pr); do
    kill -TERM "$pid" 2>/dev/null || true
  done
  wait
  if [[ $directory == /dev/shm/openzev-metrics.* ]]; then
    rm -f "$directory"/*.db "$directory/.active" || true
    rmdir "$directory" || true
  fi
}
trap shutdown EXIT
trap 'exit 0' TERM INT
"${reader[@]}" &
"$@" &
wait "$!"
