"""Независимое от Django WSGI-приложение."""
import os

wsgi_app = 'wsgi.app:application'
bind = os.getenv('WSGI_BIND', '127.0.0.1:8081')
workers = 2
worker_class = 'sync'
timeout = 30
accesslog = os.getenv('GUNICORN_ACCESS_LOG', '-')
errorlog = '-'
control_socket_disable = True
