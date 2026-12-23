import os

# (2 × processeurs) + 1 processus, comme le conseille la documentation de Gunicorn.
workers = 2 * int(os.environ["FB_CPUS"]) + 1
threads = 8
bind = "0.0.0.0:8000"
worker_tmp_dir = "/dev/shm"
