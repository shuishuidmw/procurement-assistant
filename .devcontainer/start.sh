#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
if curl -fsS --max-time 2 http://127.0.0.1:8765/api/config >/dev/null; then
  exit 0
fi
log="${TMPDIR:-/tmp}/procurement-assistant.log"
nohup python -u server.py </dev/null >"$log" 2>&1 &
for attempt in {1..10}; do
  if curl -fsS --max-time 2 http://127.0.0.1:8765/api/config >/dev/null 2>&1; then
    exit 0
  fi
  sleep 1
done
cat "$log" >&2
exit 1
