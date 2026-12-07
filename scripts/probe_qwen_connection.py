"""One small, bounded connectivity check; never print credentials."""
import json
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dotenv import load_dotenv
load_dotenv(ROOT / ".env")
from schema_to_workforce.utils.provider_registry import get_provider_registry

provider = get_provider_registry().get_model_provider("qwen3.6-27b")
url = provider.get_base_url().rstrip("/") + "/chat/completions"
payload = {"model": "qwen3.6-27b", "messages": [{"role": "user", "content": "Reply OK"}],
           "max_tokens": 8, "enable_thinking": False}
request = urllib.request.Request(url, data=json.dumps(payload).encode(),
    headers={"Authorization": "Bearer " + provider.get_api_key(), "Content-Type": "application/json"})
started = time.monotonic()
try:
    with urllib.request.urlopen(request, timeout=12) as response:
        data = json.load(response)
        print(json.dumps({"status": response.status, "seconds": round(time.monotonic() - started, 2),
                          "model": data.get("model"), "reply": data.get("choices", [{}])[0].get("message", {}).get("content")}, ensure_ascii=False))
except urllib.error.HTTPError as error:
    print(json.dumps({"status": error.code, "seconds": round(time.monotonic() - started, 2),
                      "error": error.read().decode(errors="replace")[:1200]}, ensure_ascii=False))
    sys.exit(1)
except Exception as error:
    print(json.dumps({"error_type": type(error).__name__, "error": str(error),
                      "seconds": round(time.monotonic() - started, 2)}, ensure_ascii=False))
    sys.exit(1)
