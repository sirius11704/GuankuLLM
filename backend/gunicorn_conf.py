# Gunicorn configuration file
# Server: 4-core / 7.5GB RAM — keep workers low (OOM prevention)
import multiprocessing

bind = "0.0.0.0:8000"
workers = 2  # Was cpu*2+1=9 → 9×1.4GB >> 7.5GB; 2 ≈ 2.8GB safe
worker_class = "uvicorn.workers.UvicornWorker"
preload_app = True
loglevel = "info"
accesslog = "-"
errorlog = "-"
keepalive = 120
timeout = 600
max_requests = 500
max_requests_jitter = 50
