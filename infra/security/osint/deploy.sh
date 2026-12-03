#!/bin/bash
# Deploy the OSINT pipe on the cyber VM (10.0.10.100). Idempotent.
# Requires: rootless podman, /srv/osint/bridge/ containing server.py + Dockerfile
# (copy this directory there), and a reachable CyberStrikeAI app on 127.0.0.1:8080.
set -uo pipefail

echo "=== network ==="
podman network exists osint 2>/dev/null || podman network create osint

echo "=== web-check (OSINT server, LAN :8900) ==="
if podman ps -a --format '{{.Names}}' | grep -qx web-check; then podman start web-check
else
  podman run -d --name web-check --restart unless-stopped \
    --network osint -p 8900:3000 \
    -e DISABLE_GUI=true \
    ghcr.io/lissy93/web-check:latest
fi
sleep 3
curl -sf http://127.0.0.1:8900/healthz && echo " (web-check healthy)"

echo "=== osint-mcp bridge (LAN :8910) ==="
podman build -q -t osint-bridge:local /srv/osint/bridge
podman rm -f osint-mcp 2>/dev/null
podman run -d --name osint-mcp --restart unless-stopped \
  --network osint -p 8910:8910 \
  -e WEBCHECK_URL=http://web-check:3000 \
  osint-bridge:local
sleep 5
podman ps --format '{{.Names}} {{.Status}}' | grep osint-mcp

echo "=== register in CyberStrikeAI as external MCP 'osint' ==="
PW=$(sed -n '2p' /srv/cyberstrike/.admin-password | tr -d '[:space:]')
TOKEN=$(curl -s -X POST http://127.0.0.1:8080/api/auth/login \
  -H 'Content-Type: application/json' \
  -d "{\"username\":\"admin\",\"password\":\"$PW\"}" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("token",""))')
if [ -z "$TOKEN" ]; then echo "login failed - fix /srv/cyberstrike/.admin-password and re-run"; exit 1; fi
curl -s -X PUT http://127.0.0.1:8080/api/external-mcp/osint \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"config":{"type":"http","url":"http://host.docker.internal:8910/mcp","disabled":false}}'
echo
sleep 4
echo "=== status ==="
curl -s http://127.0.0.1:8080/api/external-mcp/osint -H "Authorization: Bearer $TOKEN"
echo
