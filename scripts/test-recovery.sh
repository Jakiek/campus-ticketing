#!/usr/bin/env bash
# Failure / recovery tests for the ticket-service container.
#   (a) process crash  -> Docker restart policy brings it back
#   (b) RDS outage     -> firewall blocks 3306; /health reports 503 degraded, then recovers
#   (c) EC2 reboot     -> manual, instructions printed at the end
# Usage: ./scripts/test-recovery.sh [BASE_URL]   (default http://localhost:8080)
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/lib.sh

BASE="${1:-http://localhost:$HOST_PORT}"; BASE="${BASE%/}"
H='Content-Type: application/json'
T=$(mktemp); trap 'rm -f "$T"' EXIT


step "Setup: create a ticket that must survive both failures"
curl -s -o "$T" -X POST "$BASE/tickets" -H "$H" -d '{
  "title": "Uji recovery: listrik padam", "category": "LISTRIK", "location": "Gedung SGLC, Lantai 1",
  "reporterName": "Naufal Dzaky", "reporterEmail": "naufal@mail.ugm.ac.id"}'
ID=$(jget "$T" ticketId)
[ -n "$ID" ] || { fail "setup: could not create ticket"; exit 1; }
info "ticket id=$ID"

# ---------------------------------------------------------------- (a)
step "(a) Crash simulation: kill -9 the app process on the host"
info "NOT 'docker kill': Docker treats that as a manual stop and the restart policy ignores it."
PID=$(docker inspect -f '{{.State.Pid}}' "$CONTAINER")
RC_BEFORE=$(docker inspect -f '{{.RestartCount}}' "$CONTAINER")
info "host PID=$PID  RestartCount before=$RC_BEFORE  restart policy=$(docker inspect -f '{{.HostConfig.RestartPolicy.Name}}' "$CONTAINER")"
T0=$(date +%s)
sudo kill -9 "$PID"
info "sent SIGKILL at $(date +%T); polling until restarted and /health is 200 ..."
RECOVERED=no
for _ in $(seq 1 90); do
  RC_NOW=$(docker inspect -f '{{.RestartCount}}' "$CONTAINER" 2>/dev/null || echo "$RC_BEFORE")
  if [ "$RC_NOW" -gt "$RC_BEFORE" ] && curl -fs -m 3 "$BASE/health" >/dev/null 2>&1; then RECOVERED=yes; break; fi
  sleep 1
done
DOWNTIME=$(( $(date +%s) - T0 ))
RC_AFTER=$(docker inspect -f '{{.RestartCount}}' "$CONTAINER")
info "RestartCount before=$RC_BEFORE after=$RC_AFTER   downtime ~ ${DOWNTIME}s"
if [ "$RECOVERED" = yes ]; then pass "container restarted automatically; /health is 200 after ~${DOWNTIME}s"; else fail "container did not recover within 90s"; fi
curl -s "$BASE/health"; echo
c=$(curl -s -o "$T" -w '%{http_code}' "$BASE/tickets/$ID"); check "ticket $ID still readable after crash" 200 "$c"

# ---------------------------------------------------------------- (b)
step "(b) Database outage: block EC2 -> RDS traffic (port 3306) with a firewall rule"
if ! db_configured; then
  skip "no DB_HOST in $ENV_FILE (SQLite mode), database outage test needs RDS"
else
  DBH=$(grep -E '^DB_HOST=' "$ENV_FILE" | head -1 | cut -d= -f2-)
  DBIP=$(getent hosts "$DBH" | awk '{print $1; exit}')
  info "RDS endpoint $DBH -> $DBIP"
  info "Rule in the DOCKER-USER chain rejects container traffic to RDS:3306 (simulated RDS outage)."
  RULE=(DOCKER-USER -d "$DBIP" -p tcp --dport 3306 -j REJECT --reject-with tcp-reset)
  cleanup_rule() { sudo iptables -D "${RULE[@]}" 2>/dev/null || true; }
  trap 'cleanup_rule; rm -f "$T"' EXIT
  sudo iptables -I "${RULE[@]}"
  sleep 1
  c=$(curl -s -m 30 -o "$T" -w '%{http_code}' "$BASE/health" || true); cat "$T"; echo
  check "/health while RDS is unreachable" 503 "$c"
  case "$(cat "$T")" in *degraded*) pass "API answers 'degraded' instead of crashing";; *) fail "body does not say degraded";; esac
  check "container still running during the outage" true "$(docker inspect -f '{{.State.Running}}' "$CONTAINER")"

  info "removing the firewall rule (RDS reachable again) ..."
  cleanup_rule
  if wait_health "$BASE" 60; then pass "/health is 200 again after RDS is reachable (no restart needed)"; else fail "no recovery within 60s"; fi
  curl -s "$BASE/health"; echo
  c=$(curl -s -o "$T" -w '%{http_code}' "$BASE/tickets/$ID"); check "ticket $ID still readable after outage" 200 "$c"
fi
curl -s -o /dev/null -X DELETE "$BASE/tickets/$ID" && info "setup ticket $ID deleted"

# ---------------------------------------------------------------- (c)
cat <<'TXT'

== (c) EC2 reboot test (manual, because it drops your SSH session)
  1. Before:  ./scripts/check-after-reboot.sh        (note the ticket count)
  2. Reboot:  sudo reboot
  3. Wait ~1-2 minutes, SSH back in. If the lab gave the instance a new public IP, use that.
  4. After:   ./scripts/check-after-reboot.sh
Expected: uptime is small, 'docker ps' shows ticket-service Up (docker is enabled on boot and
the restart policy 'unless-stopped' restarts it), /health is 200 and the tickets are still there
(they live in RDS). The app retries the DB connection for ~30s at startup (DB_CONNECT_RETRIES).
TXT
summary
