import json
import time

import httpx
import pytest

from va_bakeoff.config import BakeoffSettings
from va_bakeoff.load import LLMLoad, llm_gpu_fraction, unload_all_models

URL = "http://ollama.test"
SETTINGS = BakeoffSettings(llm_model="m:8b", ollama_url=URL)


def transport(models=("m:8b",), generate=None, seen=None):
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append((request.url.path, json.loads(request.content or b"null")))
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": m} for m in models]})
        return generate or httpx.Response(200, text='{"response":"a","done":false}\n' * 3)

    return httpx.MockTransport(handler)


def test_load_fails_fast_when_unreachable():
    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    with (
        pytest.raises(RuntimeError, match="Ollama not reachable at http://ollama.test"),
        LLMLoad(SETTINGS, transport=httpx.MockTransport(handler)),
    ):
        pass


def test_load_fails_when_model_missing():
    with (
        pytest.raises(RuntimeError, match="model m:8b not pulled"),
        LLMLoad(SETTINGS, transport=transport(models=("other:latest",))),
    ):
        pass


def test_load_streams_and_counts_tokens():
    seen = []
    with LLMLoad(SETTINGS, transport=transport(seen=seen)) as load:
        time.sleep(0.05)

    assert load.tokens_generated >= 3
    body = next(body for path, body in seen if path == "/api/generate")
    assert body["stream"] is True
    assert body["options"] == {"num_ctx": 4096, "num_predict": 300}


def test_generate_failure_is_not_silent():
    broken = httpx.Response(500, text="out of memory")

    with (
        pytest.raises(RuntimeError, match="out of memory"),
        LLMLoad(SETTINGS, transport=transport(generate=broken)),
    ):
        pass


def test_unload_all_models_sends_keep_alive_zero():
    loaded = [["a:1", "b:2"], []]
    posted = []

    def handler(request):
        if request.url.path == "/api/ps":
            names = loaded.pop(0) if len(loaded) > 1 else loaded[0]
            return httpx.Response(200, json={"models": [{"name": n} for n in names]})
        posted.append(json.loads(request.content))
        return httpx.Response(200, json={"done": True})

    names = unload_all_models(URL, transport=httpx.MockTransport(handler))

    assert names == ["a:1", "b:2"]
    assert posted == [{"model": "a:1", "keep_alive": 0}, {"model": "b:2", "keep_alive": 0}]


def test_unload_reports_a_model_that_stays_loaded():
    def handler(request):
        if request.url.path == "/api/ps":
            return httpx.Response(200, json={"models": [{"name": "a:1"}]})
        return httpx.Response(200, json={"done": True})

    with pytest.raises(RuntimeError, match="still loaded: a:1"):
        unload_all_models(URL, transport=httpx.MockTransport(handler), timeout_s=0.05)


def ps(models):
    return httpx.MockTransport(lambda request: httpx.Response(200, json={"models": models}))


def test_llm_gpu_fraction():
    transport = ps([{"name": "m:8b", "size": 1000, "size_vram": 750}])

    assert llm_gpu_fraction(URL, "m:8b", transport=transport) == 0.75


def test_llm_gpu_fraction_needs_the_model_loaded():
    with pytest.raises(RuntimeError, match="m:8b is not loaded"):
        llm_gpu_fraction(URL, "m:8b", transport=ps([]))
