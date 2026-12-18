"""Gunicorn configuration for Stocker on AWS EC2."""

bind = "127.0.0.1:8000"
workers = 3
threads = 2
timeout = 60
accesslog = "-"
errorlog = "-"
loglevel = "info"
