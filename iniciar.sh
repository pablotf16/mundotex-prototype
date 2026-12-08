#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

if [ ! -x ".venv/bin/python" ]; then
  echo "Error: No se encontró el entorno virtual .venv."
  echo "Ejecuta: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"
  exit 1
fi

mkdir -p data
PID_FILE="data/mundotex.pid"

if [ -f "$PID_FILE" ]; then
  OLD_PID="$(cat "$PID_FILE" 2>/dev/null || true)"
  if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null; then
    echo "MundoTex ya está ejecutándose (PID $OLD_PID)."
    exit 0
  fi
  rm -f "$PID_FILE"
fi

if [ ! -f ".env" ] && [ -f ".env.example" ]; then
  cp .env.example .env
fi

HOST="127.0.0.1"
PORT="5000"
if [ -f ".env" ]; then
  HOST_VAL="$(grep -E '^HOST=' .env | tail -n1 | cut -d= -f2- | tr -d '[:space:]' || true)"
  PORT_VAL="$(grep -E '^PORT=' .env | tail -n1 | cut -d= -f2- | tr -d '[:space:]' || true)"
  [ -n "$HOST_VAL" ] && HOST="$HOST_VAL"
  [ -n "$PORT_VAL" ] && PORT="$PORT_VAL"
fi

nohup .venv/bin/python app.py > data/mundotex.log 2>&1 &
NEW_PID=$!
echo "$NEW_PID" > "$PID_FILE"

sleep 1
if kill -0 "$NEW_PID" 2>/dev/null; then
  echo "MundoTex iniciado en http://${HOST}:${PORT} (PID $NEW_PID)"
  echo "Para detenerlo ejecuta: ./detener.sh"
else
  echo "No se pudo iniciar MundoTex. Revisa data/mundotex.log"
  rm -f "$PID_FILE"
  exit 1
fi
