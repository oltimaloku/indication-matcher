#!/bin/sh
# The container's start. As root, hand the runtime folder (perhaps a Railway volume, mounted as root) to the
# app user; then run the server as that user. If the container already runs as a non-root user, just run.
set -e
RUNTIME_DIR="${RUNTIME_DIR:-/data}"
mkdir -p "$RUNTIME_DIR" 2>/dev/null || true
set -- uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8080}" --proxy-headers --forwarded-allow-ips='*'
if [ "$(id -u)" = "0" ]; then
  chown -R app:app "$RUNTIME_DIR"
  exec setpriv --reuid=app --regid=app --init-groups env HOME=/home/app "$@"
fi
exec "$@"
