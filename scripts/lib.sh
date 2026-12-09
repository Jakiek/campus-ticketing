#!/usr/bin/env bash
# Shared helpers, sourced by the other scripts (not executed directly).

ENV_FILE="${ENV_FILE:-$HOME/ticket-service.env}"
CONTAINER="${CONTAINER:-ticket-service}"
HOST_PORT="${HOST_PORT:-8080}"
PASSES=0
FAILS=0

pass() { printf 'PASS  %s\n' "$*"; PASSES=$((PASSES + 1)); }
fail() { printf 'FAIL  %s\n' "$*"; FAILS=$((FAILS + 1)); }
skip() { printf 'SKIP  %s\n' "$*"; }
info() { printf '      %s\n' "$*"; }
step() { printf '\n== %s\n' "$*"; }

# check "description" <expected> <actual>
check() { if [ "$2" = "$3" ]; then pass "$1 (got $3)"; else fail "$1 (expected $2, got $3)"; fi; }

summary() {
  printf '\n==== SUMMARY: %d passed, %d failed ====\n' "$PASSES" "$FAILS"
  [ "$FAILS" -eq 0 ]
}

# True when the env file points the app at a database (DB_HOST=<non-empty>).
db_configured() { [ -f "$ENV_FILE" ] && grep -Eq '^DB_HOST=.+' "$ENV_FILE"; }

# start_container IMAGE : (re)create the container.
# Uses the env file when present; the SQLite volume only when no DB_HOST is configured.
start_container() {
  local image="$1"
  local args=(-d --name "$CONTAINER" --restart unless-stopped -p "$HOST_PORT:8000")
  docker rm -f "$CONTAINER" >/dev/null 2>&1 || true
  if [ -f "$ENV_FILE" ]; then
    args+=(--env-file "$ENV_FILE")
    echo "env file : $ENV_FILE"
  else
    echo "env file : (none found at $ENV_FILE, running with defaults = SQLite)"
  fi
  if db_configured; then
    echo "storage  : Amazon RDS MySQL (no local volume)"
  else
    echo "storage  : SQLite on volume ticket-data"
    docker volume create ticket-data >/dev/null
    args+=(-v ticket-data:/data)
  fi
  docker run "${args[@]}" "$image"
}

# wait_health [BASE_URL] [SECONDS] : succeed once /health answers 200.
wait_health() {
  local base="${1:-http://localhost:$HOST_PORT}" max="${2:-60}" i
  for i in $(seq 1 "$max"); do
    if curl -fs -m 3 "$base/health" >/dev/null 2>&1; then return 0; fi
    sleep 1
  done
  return 1
}

# jget FILE KEY : print a top-level JSON field.
jget() { python3 -c 'import sys,json; v=json.load(open(sys.argv[1])).get(sys.argv[2], ""); print("" if v is None else v)' "$1" "$2"; }
