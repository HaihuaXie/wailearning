#!/usr/bin/env bash
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "Please run this script as root."
  exit 1
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"

install -m 0755 \
  "${REPO_ROOT}/scripts/renew_certificate.sh" \
  /usr/local/sbin/wailearning-renew-certificate

for native_timer in certbot-renew.timer certbot.timer; do
  if systemctl list-unit-files "${native_timer}" --no-legend 2>/dev/null \
    | grep -Fq "${native_timer}"; then
    systemctl enable --now "${native_timer}"
    echo "Native certificate renewal timer ${native_timer} is enabled and active."
    systemctl status "${native_timer}" --no-pager
    exit 0
  fi
done

echo "No native Certbot timer was found; installing the wailearning.xyz fallback timer."
install -m 0644 \
  "${REPO_ROOT}/systemd/wailearning-certbot-renew.service" \
  /etc/systemd/system/wailearning-certbot-renew.service
install -m 0644 \
  "${REPO_ROOT}/systemd/wailearning-certbot-renew.timer" \
  /etc/systemd/system/wailearning-certbot-renew.timer

systemctl daemon-reload
systemctl enable --now wailearning-certbot-renew.timer

echo "Fallback certificate renewal timer installed."
systemctl status wailearning-certbot-renew.timer --no-pager
