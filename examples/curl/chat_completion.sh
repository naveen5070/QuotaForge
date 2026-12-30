#!/usr/bin/env bash
set -euo pipefail

: "${QUOTAFORGE_API_KEY:?Set QUOTAFORGE_API_KEY first}"
BASE_URL="${QUOTAFORGE_BASE_URL:-http://localhost:8000}"

curl -sS -X POST "${BASE_URL}/v1/chat/completions" \
  -H "Authorization: Bearer ${QUOTAFORGE_API_KEY}" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "demo-chat",
    "messages": [
      {"role": "user", "content": "Explain retrieval augmented generation."}
    ],
    "max_tokens": 200,
    "temperature": 0.7
  }'
echo
