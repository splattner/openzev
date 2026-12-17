import os

from config.settings import LOGGING

# Django owns forwarded-scheme trust through NUM_PROXIES; keep Gunicorn neutral.
secure_scheme_headers = {}
forwarded_allow_ips = os.environ.get("GUNICORN_FORWARDED_ALLOW_IPS", "127.0.0.1")
control_socket = "/tmp/gunicorn.ctl"
# A page fires 8-14 API calls at once; one sync worker queues them behind the slowest.
workers = int(os.environ.get("GUNICORN_WORKERS", "3"))
# Load Django and every view module (config/wsgi.py) once in the master, before
# forking, so no first request pays for it and the workers share the code.
preload_app = True
accesslog = "-"
# Apply the same safe handlers at master startup, in Django and on reload.
logconfig_dict = LOGGING
logger_class = "config.gunicorn.AccessLogger"
