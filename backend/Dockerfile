FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
# собираем статику так же, как она будет отдаваться в продакшене (с манифестом), иначе админка падает с ошибкой 500
RUN DEBUG=0 SECRET_KEY=build-only-collectstatic python manage.py collectstatic --noinput

RUN useradd -m lightcv && mkdir -p /app/media && chown -R lightcv /app
USER lightcv

EXPOSE 8000
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py seed && gunicorn config.wsgi:application -b 0.0.0.0:8000 -w ${WEB_WORKERS:-3} --timeout 120 --access-logfile -"]
