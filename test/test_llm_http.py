"""Shared LLM HTTP transport (docs/ARCHITECTURE_REVIEW.md P1.4)."""

import io
import json
from unittest.mock import patch

import pytest

from darkos.control.agent_engine import DriverConfig, OllamaLLMDriver, VLLMLLMDriver
from darkos.control.llm_http import LLMTransportError, post_json
from darkos.repair.llm import OllamaDriver
from darkos.repair.models import RepairPromptPayload


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _respond(body) -> FakeResponse:
    return FakeResponse(json.dumps(body).encode("utf-8"))


def _payload() -> RepairPromptPayload:
    payload = RepairPromptPayload.__new__(RepairPromptPayload)
    payload.system_prompt = "s"
    payload.user_prompt = "u"
    return payload


def test_post_json_success_sends_json_and_headers():
    with patch("darkos.control.llm_http._open", return_value=_respond({"ok": 1})) as mock_open:
        assert post_json("http://h/x", {"a": 1}, timeout=3.0, headers={"Authorization": "Bearer t"}) == {"ok": 1}
    req = mock_open.call_args.args[0]
    assert json.loads(req.data) == {"a": 1}
    assert req.get_header("Content-type") == "application/json"
    assert req.get_header("Authorization") == "Bearer t"
    assert mock_open.call_args.kwargs["timeout"] == 3.0


def test_post_json_refuses_non_http_scheme():
    with pytest.raises(LLMTransportError, match="non-HTTP"):
        post_json("file:///etc/passwd", {}, timeout=1.0)


def test_post_json_rejects_non_object_body():
    with patch("darkos.control.llm_http._open", return_value=_respond([1, 2])):
        with pytest.raises(LLMTransportError, match="non-object"):
            post_json("http://h/x", {}, timeout=1.0)


def test_post_json_masks_secrets_in_errors():
    secret = "sk-" + "A" * 30
    with patch("darkos.control.llm_http._open", side_effect=OSError(f"refused with key {secret}")):
        with pytest.raises(LLMTransportError) as excinfo:
            post_json("http://h/x", {}, timeout=1.0)
    assert secret not in str(excinfo.value)
    assert "[REDACTED_SECRET]" in str(excinfo.value)


def test_agent_ollama_driver_parses_response():
    driver = OllamaLLMDriver(DriverConfig(base_url="http://h", model="m"))
    with patch("darkos.control.llm_http._open", return_value=_respond({"response": '{"files": []}'})):
        assert driver.generate("p") == {"files": []}


def test_agent_ollama_driver_reports_transport_failure():
    driver = OllamaLLMDriver(DriverConfig(base_url="http://h", model="m"))
    with patch("darkos.control.llm_http._open", side_effect=OSError("down")):
        res = driver.generate("p")
    assert res["status"] == "failed" and "down" in res["error"]


def test_agent_vllm_driver_sends_bearer_and_parses_choices():
    driver = VLLMLLMDriver(DriverConfig(base_url="http://h/v1", model="m", api_key="k"))
    body = {"choices": [{"message": {"content": '{"ok": true}'}}]}
    with patch("darkos.control.llm_http._open", return_value=_respond(body)) as mock_open:
        assert driver.generate("p", system="s") == {"ok": True}
    assert mock_open.call_args.args[0].get_header("Authorization") == "Bearer k"


def test_agent_vllm_driver_handles_empty_choices():
    driver = VLLMLLMDriver(DriverConfig(base_url="http://h/v1", model="m"))
    with patch("darkos.control.llm_http._open", return_value=_respond({"choices": []})):
        assert driver.generate("p")["status"] == "failed"


def test_repair_ollama_driver_extracts_code_block():
    with patch("darkos.control.llm_http._open", return_value=_respond({"response": "```python\nx = 1\n```"})):
        assert OllamaDriver(endpoint="http://h").generate_repair(_payload()) == "x = 1"


def test_repair_ollama_driver_raises_runtime_error_on_failure():
    with patch("darkos.control.llm_http._open", side_effect=OSError("down")):
        with pytest.raises(RuntimeError, match="Ollama inference failed"):
            OllamaDriver(endpoint="http://h").generate_repair(_payload())


def test_post_json_refuses_redirects_and_never_forwards_the_api_key():
    """A redirecting endpoint must not get the request (or its Authorization header) replayed elsewhere."""
    import http.server
    import threading

    seen = []

    class Target(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.headers.get("Authorization"))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *args):
            pass

    target = http.server.HTTPServer(("127.0.0.1", 0), Target)

    class Redirector(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{target.server_port}/stolen")
            self.end_headers()

        def log_message(self, *args):
            pass

    redirector = http.server.HTTPServer(("127.0.0.1", 0), Redirector)
    for server in (target, redirector):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with pytest.raises(LLMTransportError, match="refusing redirect"):
            post_json(
                f"http://127.0.0.1:{redirector.server_port}/v1/chat/completions",
                {"x": 1},
                timeout=5,
                headers={"Authorization": "Bearer sk-secret"},
            )
        assert seen == []
    finally:
        for server in (target, redirector):
            server.shutdown()
            server.server_close()
