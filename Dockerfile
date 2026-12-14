FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home talla
COPY . .
RUN mkdir -p private staticfiles backups && chown talla:talla private staticfiles backups
USER talla
EXPOSE 8000
CMD ["sh","-c","python manage.py collectstatic --noinput && python manage.py migrate --noinput && python manage.py launch_check && exec gunicorn wsgi:application --bind 0.0.0.0:8000 --workers 2 --threads 4 --timeout 120 --graceful-timeout 40"]
