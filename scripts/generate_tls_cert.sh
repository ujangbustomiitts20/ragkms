#!/usr/bin/env bash
set -euo pipefail

CERT_DIR="${1:-./infra/nginx/certs}"
CN="${2:-ragkms.local}"

mkdir -p "$CERT_DIR"
openssl req -x509 -nodes -days 825 -newkey rsa:2048 \
  -keyout "$CERT_DIR/ragkms.key" \
  -out "$CERT_DIR/ragkms.crt" \
  -subj "/C=ID/ST=Nusantara/O=RAG-KMS On-Premise/CN=${CN}" \
  -addext "subjectAltName=DNS:${CN},DNS:localhost,IP:127.0.0.1"

chmod 600 "$CERT_DIR/ragkms.key"
echo "TLS certificate generated in $CERT_DIR (CN=$CN)"
