import os

bind = "0.0.0.0:8000"
workers = int(os.environ.get("GUNICORN_WORKERS", "2"))
threads = int(os.environ.get("GUNICORN_THREADS", "4"))
timeout = 60
accesslog = "-"
# Ohne Abfrageteil: Der OAuth-Rücksprung enthält dort einen einmaligen Code.
access_log_format = '%(h)s "%(m)s %(U)s" %(s)s %(b)s %(M)sms'
worker_tmp_dir = "/dev/shm"  # noqa: S108 - RAM-Dateisystem laut Gunicorn-Empfehlung
max_requests = 2000
max_requests_jitter = 200
# Ungenutzte Fernsteuerung; das Dateisystem des Containers ist schreibgeschützt.
control_socket_disable = True
