#!/bin/zsh
set -euo pipefail
TEST_ROOT="$(cd "$(dirname "$0")" && pwd)"
export POLICY_DEMO_PYTHON="${POLICY_DEMO_PYTHON:-$TEST_ROOT/.venv/bin/python}"
if [[ ! -x "$POLICY_DEMO_PYTHON" && "$POLICY_DEMO_PYTHON" == "$TEST_ROOT/.venv/bin/python" ]]; then
  export POLICY_DEMO_PYTHON="$(dirname "$TEST_ROOT")/eco-policy-agent/.venv/bin/python"
fi
if [[ ! -x "$POLICY_DEMO_PYTHON" ]]; then
  echo "Python environment missing: $POLICY_DEMO_PYTHON"
  exit 1
fi
if /usr/bin/curl --silent --fail --max-time 2 http://127.0.0.1:5201/ >/dev/null && /usr/bin/curl --silent --fail --max-time 2 http://127.0.0.1:8201/health >/dev/null; then
  /usr/bin/open 'http://127.0.0.1:5201/'
  exit 0
fi
"$TEST_ROOT/start_1201_demo.command" &
TEST_SERVER_PID=$!
cleanup_test() {
  kill "$TEST_SERVER_PID" >/dev/null 2>&1 || true
}
trap cleanup_test EXIT INT TERM
TEST_READY=0
for TEST_ATTEMPT in {1..90}; do
  if ! kill -0 "$TEST_SERVER_PID" 2>/dev/null; then
    echo '1201 startup stopped. See the error above.'
    exit 1
  fi
  if /usr/bin/curl --silent --fail --max-time 2 http://127.0.0.1:5201/ >/dev/null && /usr/bin/curl --silent --fail --max-time 2 http://127.0.0.1:8201/health >/dev/null; then
    /usr/bin/open 'http://127.0.0.1:5201/'
    TEST_READY=1
    break
  fi
  sleep 1
done
if [[ "$TEST_READY" != 1 ]]; then
  echo 'Startup timed out. See the service errors above.'
  exit 1
fi
echo '1201 is ready. Keep this terminal open while testing. Press Ctrl+C to stop.'
wait "$TEST_SERVER_PID"
