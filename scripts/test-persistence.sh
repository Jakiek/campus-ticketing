#!/usr/bin/env bash
# Persistence test: data must survive destroying the container (it lives in RDS).
# Usage: ./scripts/test-persistence.sh [BASE_URL]   (default http://localhost:8080)
# Needs the running container "ticket-service" and the same ENV_FILE used to start it.
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/lib.sh

BASE="${1:-http://localhost:$HOST_PORT}"; BASE="${BASE%/}"
H='Content-Type: application/json'
B=$(mktemp); A=$(mktemp); trap 'rm -f "$B" "$A"' EXIT

step "Health before"
curl -s "$BASE/health"; echo

step "1. Create a ticket and update its status"
curl -s -o "$B" -X POST "$BASE/tickets" -H "$H" -d '{
  "title": "Uji persistensi: proyektor mati",
  "description": "Tiket uji, dibuat oleh scripts/test-persistence.sh",
  "category": "PROYEKTOR", "location": "Gedung SGLC, Ruang 3.1",
  "reporterName": "Naufal Dzaky", "reporterEmail": "naufal@mail.ugm.ac.id", "priority": "HIGH"}'
ID=$(jget "$B" ticketId)
[ -n "$ID" ] || { fail "could not create ticket"; cat "$B"; exit 1; }
pass "created ticket id=$ID"
curl -s -o "$B" -X PUT "$BASE/tickets/$ID" -H "$H" -d '{"status": "IN_PROGRESS", "assignee": "Pak Budi (teknisi)"}'
curl -s -o "$B" "$BASE/tickets/$ID"
cat "$B"; echo
check "status updated before restart" IN_PROGRESS "$(jget "$B" status)"

step "2. Destroy the container and start a brand-new one (same image, same env file, NO volume)"
IMAGE=$(docker inspect -f '{{.Config.Image}}' "$CONTAINER")
OLD_ID=$(docker inspect -f '{{.Id}}' "$CONTAINER")
info "image: $IMAGE   old container id: ${OLD_ID:0:12}"
docker rm -f "$CONTAINER" >/dev/null
RUN=(-d --name "$CONTAINER" --restart unless-stopped -p "$HOST_PORT:8000")
[ -f "$ENV_FILE" ] && RUN+=(--env-file "$ENV_FILE")
docker run "${RUN[@]}" "$IMAGE" >/dev/null
NEW_ID=$(docker inspect -f '{{.Id}}' "$CONTAINER")
info "new container id: ${NEW_ID:0:12}"
[ "$OLD_ID" != "$NEW_ID" ] && pass "container was recreated" || fail "container id unchanged"
if wait_health "$BASE" 60; then pass "/health is 200 on the new container"; else fail "/health not ready after 60s"; docker logs --tail 20 "$CONTAINER"; exit 1; fi
curl -s "$BASE/health"; echo

step "3. Read the ticket from the new container"
CODE=$(curl -s -o "$A" -w '%{http_code}' "$BASE/tickets/$ID")
echo "GET /tickets/$ID -> HTTP $CODE"
cat "$A"; echo
if python3 -c 'import sys,json; sys.exit(0 if json.load(open(sys.argv[1]))==json.load(open(sys.argv[2])) else 1)' "$B" "$A"; then
  pass "ticket $ID is identical before and after the container was destroyed"
else
  fail "ticket differs after restart"
fi

echo
info "Ticket $ID was left in the database on purpose (delete: curl -X DELETE $BASE/tickets/$ID)"
summary
