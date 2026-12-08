#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

PID_FILE="data/mundotex.pid"
if [ ! -f "$PID_FILE" ]; then
  echo "MundoTex no tiene un proceso registrado en $PID_FILE."
  exit 0
fi

PID="$(cat "$PID_FILE" 2>/dev/null || true)"
if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then
  kill "$PID"
  echo "MundoTex detenido (PID $PID)."
else
  echo "El proceso ya no estaba activo."
fi
rm -f "$PID_FILE"
