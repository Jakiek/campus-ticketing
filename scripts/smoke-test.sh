#!/usr/bin/env bash
# Exercise all CRUD endpoints and print HTTP status codes.
# Usage: ./scripts/smoke-test.sh [BASE_URL]   (default http://localhost:8080)
set -euo pipefail
BASE="${1:-http://localhost:8080}"
BASE="${BASE%/}"
H='Content-Type: application/json'
TMP=$(mktemp)

req() {  # method path [json]
  local code
  if [ $# -ge 3 ]; then
    code=$(curl -s -o "$TMP" -w '%{http_code}' -X "$1" "$BASE$2" -H "$H" -d "$3")
  else
    code=$(curl -s -o "$TMP" -w '%{http_code}' -X "$1" "$BASE$2")
  fi
  printf '%-7s %-22s -> HTTP %s\n' "$1" "$2" "$code"
  [ -s "$TMP" ] && { cat "$TMP"; echo; }
  echo
}

echo "Target: $BASE"; echo
req GET /health

req POST /tickets '{
  "title": "AC ruang 2.3 tidak dingin",
  "description": "AC menyala tapi hanya keluar angin biasa sejak pagi.",
  "category": "AC",
  "location": "Gedung SGLC, Ruang 2.3",
  "reporterName": "Naufal Dzaky",
  "reporterEmail": "naufal@mail.ugm.ac.id",
  "priority": "HIGH"
}'
ID=$(python3 -c 'import sys,json; print(json.load(open(sys.argv[1]))["ticketId"])' "$TMP")

req GET  /tickets
req GET  "/tickets/$ID"
req PUT  "/tickets/$ID" '{"status": "IN_PROGRESS", "assignee": "Pak Budi (teknisi)"}'
req DELETE "/tickets/$ID"
req GET  "/tickets/$ID"
rm -f "$TMP"
echo "Expected: 200, 201, 200, 200, 200, 204, 404"
