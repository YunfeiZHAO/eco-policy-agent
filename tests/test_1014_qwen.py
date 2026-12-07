import json
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from openai.types.chat import ChatCompletion

from schema_to_workforce.utils import provider_registry as providers
from schema_to_workforce.utils import model_utils as models


def isolated_registry(tmp_path, monkeypatch):
    registry = providers.ProviderRegistry(str(tmp_path / "providers"))
    monkeypatch.setattr(providers, "_registry", registry)
    return registry


def test_qwen_is_listed_and_default_even_before_key_entry(tmp_path, monkeypatch):
    isolated_registry(tmp_path, monkeypatch)
    monkeypatch.delenv("QWEN_API_KEY", raising=False)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-deepseek-key")
    assert models.get_default_model_key() == "qwen3.6-27b"
    from schema_to_workforce.backend.app import app
    client = TestClient(app)
    response = client.get("/api/models")
    assert response.status_code == 200
    assert response.json()["default_model"] == "qwen3.6-27b"
    assert response.json()["models"]["qwen"]["qwen3.6-27b"] == "Qwen3.6 27B"
    # Importing the app loads the user's local .env; isolate this missing-key case
    # after that import too, so a newly saved real key does not affect the test.
    monkeypatch.delenv("QWEN_API_KEY", raising=False)
    import pytest
    with pytest.raises(ValueError, match="QWEN_API_KEY"):
        models.create_model()


def test_qwen_factory_and_request_use_selected_endpoint_and_model(tmp_path, monkeypatch):
    isolated_registry(tmp_path, monkeypatch)
    monkeypatch.setenv("QWEN_API_KEY", "test-qwen-key")
    monkeypatch.setenv("QWEN_BASE_URL", providers.QWEN_DEFAULT_BASE_URL)
    model = models.create_model()
    assert str(model.model_type) == "qwen3.6-27b"
    assert model.token_limit == 245760
    assert model.evidence_input_budget == 196608
    assert model.model_config_dict["max_tokens"] == 8192
    assert str(model._client.base_url).rstrip("/") == providers.QWEN_DEFAULT_BASE_URL
    completion = ChatCompletion.model_validate({
        "id": "test-completion", "created": 0, "object": "chat.completion",
        "model": "qwen3.6-27b", "choices": [{"index": 0, "finish_reason": "stop",
        "message": {"role": "assistant", "content": '{"code":"1"}'}}]})
    with patch.object(model._client.chat.completions, "create", return_value=completion) as call:
        response = model.run([{"role": "user", "content": "unchanged input"}])
    assert response.choices[0].message.content == '{"code":"1"}'
    assert call.call_args.kwargs["model"] == "qwen3.6-27b"
    assert call.call_args.kwargs["extra_body"] == {"enable_thinking": False}
    assert call.call_args.kwargs["messages"][0]["content"] == "unchanged input"


def test_custom_qwen_endpoint_has_no_aliyun_only_parameters(tmp_path, monkeypatch):
    isolated_registry(tmp_path, monkeypatch)
    monkeypatch.setenv("QWEN_API_KEY", "test-qwen-key")
    monkeypatch.setenv("QWEN_BASE_URL", "http://localhost:9000/v1")
    model = models.create_model("qwen3.6-27b")
    assert str(model._client.base_url).rstrip("/") == "http://localhost:9000/v1"
    assert not model.model_config_dict.get("extra_body", {}).get("enable_thinking")
    assert "enable_thinking" not in (model.model_config_dict.get("extra_body") or {})


def test_deepseek_explicit_selection_keeps_original_factory_options(tmp_path, monkeypatch):
    isolated_registry(tmp_path, monkeypatch)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-deepseek-key")
    monkeypatch.setenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    with patch.object(models.ModelFactory, "create") as factory:
        models.create_model("deepseek-chat")
    assert factory.call_args.kwargs["model_type"] == "deepseek-chat"
    assert factory.call_args.kwargs["url"] == "https://api.deepseek.com"
    assert "model_config_dict" not in factory.call_args.kwargs


def test_settings_persist_qwen_key_and_base_url_to_new_local_env(tmp_path, monkeypatch):
    from schema_to_workforce.backend import app as backend
    env_file = tmp_path / ".env"
    env_file.write_text("EXISTING_SETTING=unchanged\nQWEN_BASE_URL=old\n")
    monkeypatch.setattr(backend, "_ENV_FILE", env_file)
    monkeypatch.setattr(backend, "_SSM_PREFIX", "")
    for variable in backend._KEY_ENV_MAP.values():
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.delenv("QWEN_BASE_URL", raising=False)
    client = TestClient(backend.app)
    response = client.put("/api/keys", json={"qwen_api_key": "test-qwen-private-key",
        "qwen_base_url": "http://localhost:9000/v1"})
    assert response.status_code == 200
    saved = env_file.read_text()
    assert "QWEN_API_KEY=test-qwen-private-key" in saved
    assert "QWEN_BASE_URL=http://localhost:9000/v1" in saved
    assert "EXISTING_SETTING=unchanged" in saved
    visible = client.get("/api/keys")
    assert "test-qwen-private-key" not in visible.text
    assert visible.json()["qwen_base_url"] == "http://localhost:9000/v1"
    assert visible.json()["qwen_api_key"]


def test_migrated_database_configs_change_only_default_model():
    root = Path(__file__).resolve().parents[1]
    original = next((p / "1013 version" for p in root.parents if (p / "1013 version").is_dir()), None)
    if original is None:
        import pytest
        pytest.skip("Historical 1013 database configuration snapshot unavailable")
    paths = list((root / "data/databases").glob("*/config.json"))
    if any(not (original / path.relative_to(root)).exists() for path in paths):
        import pytest
        pytest.skip("Historical 1013 configuration snapshot is incomplete for the current database set")
    for path in paths:
        before = json.loads((original / path.relative_to(root)).read_text())
        after = json.loads(path.read_text())
        assert after.pop("default_model") == "qwen3.6-27b"
        before.pop("default_model", None)
        assert before == after
