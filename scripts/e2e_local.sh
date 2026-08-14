#!/usr/bin/env bash
# Documents and runs the opt-in end-to-end check against locally running P1-P4 services.
#
# This script is never called from CI. It assumes a human has already started the four
# upstream services and the gateway, each from its own repository, in its own terminal.
# Nothing here clones, vendors, or deploys those services.
#
#   Terminal 1 - P1 production-rag             (expected on http://127.0.0.1:8000)
#       cd ../production-rag
#       docker compose up -d --build   # P1 needs its own Qdrant; see its README
#
#   Terminal 2 - P2 agentic-rag-research       (expected on http://127.0.0.1:8010)
#       cd ../agentic-rag-research
#       .venv/bin/python -m uvicorn agentic_rag.main:app --port 8010
#
#   Terminal 3 - P3 multi-agent-orchestration  (expected on http://127.0.0.1:8030)
#       cd ../multi-agent-orchestration
#       .venv/bin/python -m uvicorn mao.main:app --port 8030
#
#   Terminal 4 - P4 repomind                   (expected on http://127.0.0.1:8020)
#       cd ../repomind
#       .venv/bin/python -m uvicorn repomind.main:app --port 8020
#
#   Terminal 5 - P5 gateway                    (expected on http://127.0.0.1:8080)
#       export PRODUCTION_RAG_URL=http://127.0.0.1:8000
#       export AGENTIC_RAG_URL=http://127.0.0.1:8010
#       export MAO_URL=http://127.0.0.1:8030
#       export REPOMIND_URL=http://127.0.0.1:8020
#       .venv/bin/python -m uvicorn gateway.main:app --port 8080
#
# The exact module path of each upstream belongs to that repository's README; check there if a
# command above has drifted. Then run this script from the gateway repository root.

set -euo pipefail

GATEWAY_URL="${GATEWAY_URL:-http://127.0.0.1:8080}"
PRODUCTION_RAG_URL="${PRODUCTION_RAG_URL:-http://127.0.0.1:8000}"
AGENTIC_RAG_URL="${AGENTIC_RAG_URL:-http://127.0.0.1:8010}"
MAO_URL="${MAO_URL:-http://127.0.0.1:8030}"
REPOMIND_URL="${REPOMIND_URL:-http://127.0.0.1:8020}"
GATEWAY_API_KEYS="${GATEWAY_API_KEYS:-dev-local}"
PYTHON="${PYTHON:-.venv/bin/python}"

down=()
for entry in \
  "P5 gateway|${GATEWAY_URL}" \
  "P1 rag|${PRODUCTION_RAG_URL}" \
  "P2 research|${AGENTIC_RAG_URL}" \
  "P3 mao|${MAO_URL}" \
  "P4 repomind|${REPOMIND_URL}"; do
  name="${entry%%|*}"
  url="${entry##*|}/health"
  if curl -fsS --max-time 5 "${url}" >/dev/null 2>&1; then
    echo "ok   ${name} ${url}"
  else
    echo "down ${name} ${url}"
    down+=("${name}")
  fi
done

if [ "${#down[@]}" -gt 0 ]; then
  echo
  echo "Not running: ${down[*]}. Start them as documented in this script's header."
  exit 1
fi

export RUN_PORTFOLIO_E2E=1
export GATEWAY_URL PRODUCTION_RAG_URL AGENTIC_RAG_URL MAO_URL REPOMIND_URL GATEWAY_API_KEYS

echo
echo "Running opt-in E2E against live services (never a CI gate)."
exec "${PYTHON}" -m pytest -m e2e -v
