#!/bin/zsh
set -e

DEMO_ROOT="$(cd "$(dirname "$0")" && pwd)"
DEMO_PYTHON="${POLICY_DEMO_PYTHON:-$DEMO_ROOT/.venv/bin/python}"
if [ ! -x "$DEMO_PYTHON" ] && [ -z "${POLICY_DEMO_PYTHON:-}" ]; then
  DEMO_PYTHON="$(dirname "$DEMO_ROOT")/eco-policy-agent/.venv/bin/python"
fi
cd "$DEMO_ROOT"
if [ ! -x "$DEMO_PYTHON" ]; then
  echo "Python environment missing: $DEMO_PYTHON"
  exit 1
fi
export PYTHONPATH="$DEMO_ROOT/src"
export PYTHONDONTWRITEBYTECODE=1
export VITE_BACKEND_URL="http://127.0.0.1:8207"
export FRONTEND_HOST="127.0.0.1"
export FRONTEND_PORT=5207
export ENV_FILE_PATH="$DEMO_ROOT/.env"

"$DEMO_PYTHON" -c 'from pathlib import Path; import schema_to_workforce.agents.multi_agent_workflow as m; from schema_to_workforce.rag.evidence_context import EVIDENCE_VERSION; from schema_to_workforce.rag.coverage_retrieval import POLICY; from schema_to_workforce.rag.coding_basis import VERIFICATION_POLICY; root=Path.cwd(); assert Path(m.__file__).resolve().is_relative_to(root), m.__file__; print("Backend source:",m.__file__); print("Evidence version:",EVIDENCE_VERSION); print("Retrieval policy:",POLICY); print("Result review policy:",VERIFICATION_POLICY)'
if [ "${1:-}" = "--check" ]; then
  exit 0
fi
for DEMO_PORT in 8207 5207; do
  if lsof -nP -iTCP:"$DEMO_PORT" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Port $DEMO_PORT is in use. Stop the existing 1207version demo before restarting."
    exit 1
  fi
done

DEMO_BACKEND_PID=""
DEMO_FRONTEND_PID=""
cleanup() {
  [ -z "$DEMO_BACKEND_PID" ] || kill "$DEMO_BACKEND_PID" >/dev/null 2>&1 || true
  [ -z "$DEMO_FRONTEND_PID" ] || kill "$DEMO_FRONTEND_PID" >/dev/null 2>&1 || true
}
trap cleanup INT TERM EXIT
"$DEMO_PYTHON" -m uvicorn schema_to_workforce.backend.app:app --host 127.0.0.1 --port 8207 &
DEMO_BACKEND_PID=$!
npm --prefix frontend run dev -- --host 127.0.0.1 --port 5207 --strictPort &
DEMO_FRONTEND_PID=$!
echo "1207version demo: http://127.0.0.1:5207/"
echo "Backend: http://127.0.0.1:8207/health"
echo "Press Ctrl+C to stop both services."
wait
