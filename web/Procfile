release: python manage.py migrate --fake-initial --noinput
web: gunicorn config.wsgi --workers 1 --threads 8 --no-control-socket
