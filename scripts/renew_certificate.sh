#!/usr/bin/env bash
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "Please run this script as root."
  exit 1
fi

CERT_NAME="${CERT_NAME:-www.wailearning.xyz}"
CERT_DIR="/etc/letsencrypt/live/${CERT_NAME}"
CERT_FILE="${CERT_DIR}/fullchain.pem"
FORCE_RENEWAL="${FORCE_RENEWAL:-0}"

if ! command -v certbot >/dev/null 2>&1; then
  echo "certbot is not installed."
  exit 1
fi

if [[ ! -f "${CERT_FILE}" ]]; then
  echo "Certificate ${CERT_NAME} does not exist yet; initial issuance must be run first."
  if [[ "${FORCE_RENEWAL}" == "1" ]]; then
    exit 1
  fi
  exit 0
fi

certbot_args=(
  renew
  --cert-name "${CERT_NAME}"
  --quiet
  --deploy-hook "nginx -t && systemctl reload nginx"
)

if [[ "${FORCE_RENEWAL}" == "1" ]]; then
  certbot_args+=(--force-renewal)
fi

certbot "${certbot_args[@]}"

if ! openssl x509 -checkend 0 -noout -in "${CERT_FILE}"; then
  echo "Certificate ${CERT_NAME} is still expired after the renewal attempt."
  exit 1
fi

echo "Certificate ${CERT_NAME} is valid."
openssl x509 -noout -subject -issuer -dates -in "${CERT_FILE}"
