#!/usr/bin/env bash
# Security / input-validation checks. Docker and RDS checks are skipped when the
# container is not present (so the HTTP checks also run against a local dev server).
# Usage: ./scripts/test-security.sh [BASE_URL]   (default http://localhost:8080)
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/lib.sh

BASE="${1:-http://localhost:$HOST_PORT}"; BASE="${BASE%/}"
H='Content-Type: application/json'
T=$(mktemp); trap 'rm -f "$T"' EXIT
GOOD='{"title":"Tiket uji keamanan","category":"AC","location":"Gedung SGLC","reporterName":"Naufal Dzaky","reporterEmail":"naufal@mail.ugm.ac.id"}'

# code METHOD PATH [BODY] -> prints HTTP status; response body goes to $T
code() {
  if [ $# -ge 3 ]; then curl -s -o "$T" -w '%{http_code}' -X "$1" "$BASE$2" -H "$H" -d "$3"
  else curl -s -o "$T" -w '%{http_code}' -X "$1" "$BASE$2"; fi
}

echo "Target: $BASE"
curl -fs -m 5 "$BASE/health" >/dev/null || { fail "service not reachable at $BASE"; summary; exit 1; }

step "1. Input validation (expect 4xx, never 5xx)"
check "invalid email            -> 422" 422 "$(code POST /tickets "${GOOD/naufal@mail.ugm.ac.id/bukan-email}")"
check "unknown category         -> 422" 422 "$(code POST /tickets "${GOOD/\"AC\"/\"PLUMBING\"}")"
check "title too short          -> 422" 422 "$(code POST /tickets "${GOOD/Tiket uji keamanan/ab}")"
check "malformed JSON           -> 422" 422 "$(code POST /tickets '{"title": ')"
check "non-integer id           -> 422" 422 "$(code GET /tickets/abc)"
check "bad status filter        -> 422" 422 "$(code GET '/tickets?status=DONE')"
OKID=$(code POST /tickets "$GOOD"); ID=$(jget "$T" ticketId)
check "valid create             -> 201" 201 "$OKID"
check "empty PUT body           -> 400" 400 "$(code PUT "/tickets/$ID" '{}')"
code DELETE "/tickets/$ID" >/dev/null
check "unknown id GET           -> 404" 404 "$(code GET /tickets/99999999)"
check "unknown id PUT           -> 404" 404 "$(code PUT /tickets/99999999 '{"status":"CLOSED"}')"

step "2. SQL injection is stored as plain text"
PAYLOAD="x'); DROP TABLE tickets;--"
BODY=$(python3 -c 'import json,sys; d=json.loads(sys.argv[1]); d["title"]=sys.argv[2]; d["description"]="\" OR 1=1 --"; print(json.dumps(d))' "$GOOD" "$PAYLOAD")
check "create ticket with SQLi title -> 201" 201 "$(code POST /tickets "$BODY")"
SID=$(jget "$T" ticketId)
code GET "/tickets/$SID" >/dev/null
check "title returned literally" "$PAYLOAD" "$(jget "$T" title)"
check "tickets table still works (GET /tickets) -> 200" 200 "$(code GET /tickets)"
check "injection via filter value rejected -> 422" 422 "$(code GET "/tickets?category=AC'%20OR%20'1'='1")"
check "cleanup: delete injection ticket -> 204" 204 "$(code DELETE "/tickets/$SID")"

step "3. Container hardening and TLS to the database"
if command -v docker >/dev/null 2>&1 && docker inspect "$CONTAINER" >/dev/null 2>&1; then
  check "container runs as non-root (uid)" 1001 "$(docker exec "$CONTAINER" id -u)"
  info "user: $(docker exec "$CONTAINER" id)"
  PASSWORD_IN_IMAGE=$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$CONTAINER" | grep -c '^DB_PASSWORD=' || true)
  info "DB_PASSWORD is injected at run time via --env-file (present in container env: $PASSWORD_IN_IMAGE); not baked into the image"
else
  skip "container '$CONTAINER' not found: skipping docker checks"
fi
curl -s -o "$T" "$BASE/health"
DBKIND=$(jget "$T" database)
info "/health -> $(cat "$T")"
if [ "$DBKIND" = mysql ]; then
  CIPHER=$(jget "$T" db_tls_cipher)
  if [ -n "$CIPHER" ]; then pass "database connection uses TLS (cipher: $CIPHER)"; else fail "db_tls_cipher is empty: connection is NOT encrypted"; fi
else
  skip "database=$DBKIND (SQLite): no TLS check"
fi

step "4. No secrets in git"
if LEAK=$(git ls-files | grep -Ei '(^|/)\.env(\..*)?$|\.pem$|\.env$' | grep -v '\.env\.example$'); [ -n "$LEAK" ]; then
  fail "secret-like files tracked by git:"; echo "$LEAK"
else
  pass "git ls-files has no .env / .pem files"
fi

summary
