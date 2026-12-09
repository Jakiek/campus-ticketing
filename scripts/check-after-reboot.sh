#!/usr/bin/env bash
# Run after an EC2 reboot (or any time) to show that the service came back by itself.
# Usage: ./scripts/check-after-reboot.sh [BASE_URL]   (default http://localhost:8080)
set -uo pipefail
BASE="${1:-http://localhost:${HOST_PORT:-8080}}"; BASE="${BASE%/}"

echo "== uptime";            uptime; echo "booted: $(uptime -s 2>/dev/null || true)"
echo; echo "== docker ps";    docker ps --filter name=ticket-service --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}'
echo; echo "== restart policy / count"
docker inspect -f 'policy={{.HostConfig.RestartPolicy.Name}} restarts={{.RestartCount}} startedAt={{.State.StartedAt}}' ticket-service 2>/dev/null || echo "container not found"
echo; echo "== GET /health"
code=$(curl -s -m 5 -o /tmp/.health.$$ -w '%{http_code}' "$BASE/health" || true); cat /tmp/.health.$$ 2>/dev/null; echo; rm -f /tmp/.health.$$
echo; echo "== GET /tickets"
curl -s -m 5 "$BASE/tickets"; echo
echo
if [ "$code" = 200 ]; then echo "PASS  service is healthy after boot"; else echo "FAIL  /health returned HTTP ${code:-none}"; exit 1; fi
