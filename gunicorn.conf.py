"""Django WSGI: ровно два синхронных worker-процесса."""
import os

wsgi_app = 'application.wsgi:application'
bind = os.getenv('GUNICORN_BIND', '127.0.0.1:8003')
workers = 2
worker_class = 'sync'
timeout = 30
accesslog = os.getenv('GUNICORN_ACCESS_LOG', '-')
errorlog = '-'
capture_output = True
control_socket_disable = True
