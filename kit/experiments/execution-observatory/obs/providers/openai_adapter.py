"""Standard-library OpenAI adapter, one HTTP attempt, hard process deadline.

API reference: https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create
The child process reads the key from the environment; headers/errors never enter evidence.
"""
import json
import multiprocessing
import os
import urllib.request
from .base import ProviderAdapter, ProviderError, Result
from ..events import encoded

ENDPOINT = "https://api.openai.com/v1/chat/completions"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _http_worker(pipe, raw, timeout):
    try:
        key = os.environ.get("OPENAI_API_KEY")
        if not key:
            pipe.send((False, "API_KEY_UNAVAILABLE"))
            return
        request = urllib.request.Request(ENDPOINT, data=raw, method="POST", headers={
            "Authorization": "Bearer " + key, "Content-Type": "application/json"})
        # No automatic redirects, retries, tools, or model fallback.
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=timeout) as response:
            body = response.read(4 * 1024 * 1024 + 1)
            if len(body) > 4 * 1024 * 1024:
                pipe.send((False, "RESPONSE_TOO_LARGE"))
                return
            pipe.send((True, body, response.headers.get("x-request-id")))
    except Exception as exc:
        # Exception text may include server/user material. Persist only its class.
        pipe.send((False, type(exc).__name__))
    finally:
        pipe.close()


class OpenAIAdapter(ProviderAdapter):
    name = "openai"

    def generate(self, messages, model_config, tool_policy):
        if not model_config.get("model"):
            raise ProviderError("MODEL_REQUIRED")
        if tool_policy:
            raise ProviderError("TOOLS_OUT_OF_SLICE")
        payload = {"model": model_config["model"], "messages": messages,
                   "response_format": {"type": "json_object"}, "store": False,
                   "max_completion_tokens": model_config.get("max_completion_tokens", 1600)}
        for name, api_name in (("temperature", "temperature"), ("reasoning", "reasoning_effort")):
            if model_config.get(name) is not None:
                payload[api_name] = model_config[name]
        raw = encoded(payload)
        self.on_send(raw)
        context = multiprocessing.get_context("spawn")
        parent, child = context.Pipe(duplex=False)
        process = context.Process(target=_http_worker,
                                  args=(child, raw, model_config["timeout"]), daemon=True)
        process.start()
        child.close()
        try:
            if not parent.poll(model_config["timeout"]):
                raise ProviderError("API_TIMEOUT")
            try:
                result = parent.recv()
            except EOFError:
                raise ProviderError("TRANSPORT_EXITED") from None
            if not result[0]:
                raise ProviderError(result[1])
            body, receipt_id = result[1:]
        finally:
            if process.is_alive():
                process.terminate()
            process.join(timeout=2)
            if process.is_alive():
                process.kill()
                process.join(timeout=2)
            parent.close()
        # Preserve actual raw bytes even when JSON/content parsing fails downstream.
        try:
            data = json.loads(body)
            text = data["choices"][0]["message"]["content"]
            if not isinstance(text, str):
                text = ""
            actual = data.get("model", "UNKNOWN")
            usage = data.get("usage")
        except (ValueError, KeyError, IndexError, TypeError):
            text, actual, usage = "", "UNKNOWN", None
        return Result(raw, body, text, actual, usage, [],
                      {"kind": "HTTP_RESPONSE", "request_id": receipt_id, "network": True})
