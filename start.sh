#!/bin/bash
# Start Manga Translator Service

HOST="${HOST:-0.0.0.0}"
PORT="${PORT:-7865}"

cd "$(dirname "$0")"

echo "🚀 Manga Translator AI Service"
echo "   Web UI: http://localhost:${PORT}"
echo "   API:    http://localhost:${PORT}/api/translate"
echo "   Docs:   http://localhost:${PORT}/docs"
echo ""

exec python3 service.py