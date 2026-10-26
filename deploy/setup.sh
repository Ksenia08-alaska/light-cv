#!/usr/bin/env bash
# Создаёт deploy/.env для сервера. Секреты (пароль базы, SECRET_KEY) генерируются сами,
# ключ ИИ и пароль почты вводятся с клавиатуры и никуда, кроме этого файла, не попадают.
# Запуск:  bash setup.sh 87-232-65-196.sslip.io
set -e
cd "$(dirname "$0")"
DOMAIN="${1:?Укажите адрес API, например: bash setup.sh 87-232-65-196.sslip.io}"
if [ -f .env ]; then
  read -rp ".env уже есть. Перезаписать? (y/N) " a; [ "$a" = "y" ] || exit 0
fi
read -rp "Адрес кабинета [https://lightcv-app.vercel.app]: " APP; APP=${APP:-https://lightcv-app.vercel.app}
read -rp "Адрес лендинга [https://light-cv-six.vercel.app]: " SITE; SITE=${SITE:-https://light-cv-six.vercel.app}
read -rsp "Ключ OpenRouter (sk-or-..., ввод не виден): " AIKEY; echo
read -rp "Почта, с которой уходят письма (Gmail): " MAILUSER
read -rsp "Пароль приложения Gmail (16 букв, без пробелов, ввод не виден): " MAILPASS; echo
read -rp "Куда слать уведомления команде Light CV [$MAILUSER]: " NOTIFY; NOTIFY=${NOTIFY:-$MAILUSER}
MAILPASS=$(echo "$MAILPASS" | tr -d ' ')
# адреса без https:// дополняем сами
fix() { case "$1" in http://*|https://*) echo "${1%/}";; *) echo "https://${1%/}";; esac; }
APP=$(fix "$APP"); SITE=$(fix "$SITE")
umask 077
cat > .env <<ENV
API_DOMAIN=$DOMAIN
API_PORT=8010
WEB_WORKERS=2
CELERY_CONCURRENCY=2
POSTGRES_PASSWORD=$(openssl rand -hex 24)
SECRET_KEY=$(openssl rand -hex 40)
ALLOWED_HOSTS=$DOMAIN
CSRF_TRUSTED_ORIGINS=https://$DOMAIN
APP_URL=$APP
SITE_URL=$SITE
API_URL=https://$DOMAIN
CORS_ALLOWED_ORIGINS=$APP,$SITE

OPENROUTER_API_KEY=$AIKEY
OPENROUTER_MODEL=anthropic/claude-sonnet-4.5

EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=465
EMAIL_USE_SSL=1
EMAIL_USE_TLS=0
EMAIL_HOST_USER=$MAILUSER
EMAIL_HOST_PASSWORD=$MAILPASS
DEFAULT_FROM_EMAIL=Light CV <$MAILUSER>
PLATFORM_NOTIFY_EMAILS=$NOTIFY
ENV
echo "Готово: $(pwd)/.env создан (доступ только у root)."
