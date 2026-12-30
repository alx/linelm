#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
docker compose version >/dev/null
if [[ -z "${LINE_IP:-}" ]]; then
    LINE_IP=$(tailscale ip -4 | head -1)
fi
export LINE_IP
python3 - <<'PY'
from ipaddress import IPv4Address, IPv4Network
import os
ip = IPv4Address(os.environ['LINE_IP'])
if not any(ip in IPv4Network(n) for n in ('100.64.0.0/10','10.0.0.0/8','192.168.0.0/16','172.16.0.0/12','127.0.0.1/32')):
    raise SystemExit('Choose the host Tailscale or private LAN IPv4 address')
PY
mkdir -p private
if [[ ! -s private/password ]]; then openssl rand -hex 18 > private/password; fi
password=$(cat private/password)
[[ "$password" =~ ^[0-9a-f]{36}$ ]]
sed -e "s/@IP@/$LINE_IP/g" -e "s/@PASSWORD@/$password/g" pbx/pjsip.template > private/pjsip.new
mv private/pjsip.new private/pjsip.conf
printf 'LINE_IP=%s\n' "$LINE_IP" > private/compose.env
docker compose build voice
docker compose up -d --force-recreate --wait --wait-timeout 150
printf 'SIP TCP %s:5060, user 1000. Read private/password locally. Dial 5001.\n' "$LINE_IP"
