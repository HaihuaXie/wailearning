#!/usr/bin/env bash
set -euo pipefail

APP_URL="${APP_URL:-https://wailearning.xyz}"
API_HEALTH_URL="${API_HEALTH_URL:-${APP_URL}/health}"
BACKEND_SERVICE="${BACKEND_SERVICE:-ddclass-backend}"
CERT_NAME="${CERT_NAME:-www.wailearning.xyz}"
CERT_FILE="/etc/letsencrypt/live/${CERT_NAME}/fullchain.pem"
CERT_RENEWAL_TIMER="${CERT_RENEWAL_TIMER:-}"

if [[ -z "${CERT_RENEWAL_TIMER}" ]]; then
  for timer_candidate in certbot-renew.timer certbot.timer wailearning-certbot-renew.timer; do
    if systemctl list-unit-files "${timer_candidate}" --no-legend 2>/dev/null \
      | grep -Fq "${timer_candidate}"; then
      CERT_RENEWAL_TIMER="${timer_candidate}"
      break
    fi
  done
fi

if [[ -z "${CERT_RENEWAL_TIMER}" ]]; then
  echo "No certificate renewal timer is installed."
  exit 1
fi

echo "==> systemd status"
systemctl --no-pager --full status "${BACKEND_SERVICE}" || true

echo "==> local backend health"
curl -fsS http://127.0.0.1:8001/health
echo

echo "==> public health"
curl -fsS "${API_HEALTH_URL}"
echo

echo "==> nginx config test"
nginx -t

echo "==> TLS certificate"
openssl x509 -checkend 0 -noout -in "${CERT_FILE}"
openssl x509 -noout -subject -issuer -dates -in "${CERT_FILE}"

echo "==> certificate renewal timer"
systemctl is-enabled --quiet "${CERT_RENEWAL_TIMER}"
systemctl is-active --quiet "${CERT_RENEWAL_TIMER}"

echo "==> recent backend logs"
journalctl -u "${BACKEND_SERVICE}" -n 30 --no-pager || true
