"""Background LLM load on Ollama, and unloading models before GPU measurements."""

import json
import threading
import time
from typing import Self

import httpx

from va_bakeoff.config import BakeoffSettings

PROMPT = "Tell a long, detailed story about a night market in Kuala Lumpur."
NUM_PREDICT = 300


class LLMLoad:
    """Keeps the LLM generating while the block runs. Enter returns once tokens flow."""

    def __init__(
        self,
        settings: BakeoffSettings,
        transport: httpx.BaseTransport | None = None,
        first_token_timeout_s: float = 180.0,
    ):
        self.settings = settings
        self.tokens_generated = 0
        self._transport = transport
        self._first_token_timeout_s = first_token_timeout_s
        self._stop = threading.Event()
        self._started = threading.Event()
        self._error: str | None = None

    def __enter__(self) -> Self:
        url, model = self.settings.ollama_url, self.settings.llm_model
        self._client = httpx.Client(base_url=url, transport=self._transport)
        try:
            try:
                response = self._client.get("/api/tags", timeout=2.0)
                response.raise_for_status()
            except httpx.HTTPError as exc:
                raise RuntimeError(f"Ollama not reachable at {url}: {exc}") from exc
            names = {m["name"] for m in response.json()["models"]}
            if model not in names and f"{model}:latest" not in names:
                raise RuntimeError(f"model {model} not pulled (ollama pull {model})")
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()
            if not self._started.wait(self._first_token_timeout_s):
                self._stop.set()
                raise RuntimeError(f"{model} produced no token in {self._first_token_timeout_s} s")
            if self._error:
                self._thread.join()
                raise RuntimeError(f"LLM load failed: {self._error}")
        except BaseException:
            self._client.close()
            raise
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self._stop.set()
        self._thread.join(timeout=60)
        self._client.close()
        if self._error and exc_type is None:
            raise RuntimeError(f"LLM load stopped during the measurement: {self._error}")

    def _run(self) -> None:
        body = {
            "model": self.settings.llm_model,
            "prompt": PROMPT,
            "stream": True,
            "options": {"num_ctx": self.settings.llm_num_ctx, "num_predict": NUM_PREDICT},
        }
        try:
            while not self._stop.is_set():
                self._generate_once(body)
        except (httpx.HTTPError, RuntimeError, ValueError) as exc:
            self._error = str(exc)
        finally:
            self._started.set()

    def _generate_once(self, body: dict) -> None:
        got_token = False
        timeout = httpx.Timeout(self._first_token_timeout_s, connect=2.0)
        with self._client.stream("POST", "/api/generate", json=body, timeout=timeout) as response:
            if response.is_error:
                raise RuntimeError(f"HTTP {response.status_code}: {response.read().decode()}")
            for line in response.iter_lines():
                if not line:
                    continue
                chunk = json.loads(line)
                if "error" in chunk:
                    raise RuntimeError(chunk["error"])
                if not chunk.get("done"):
                    got_token = True
                    self.tokens_generated += 1
                    self._started.set()
                if self._stop.is_set():
                    return
        if not got_token:
            raise RuntimeError("generate returned no tokens")


def unload_all_models(
    url: str, transport: httpx.BaseTransport | None = None, timeout_s: float = 60.0
) -> list[str]:
    """Unload every model Ollama holds. Returns their names once /api/ps is empty."""
    with httpx.Client(base_url=url, transport=transport, timeout=timeout_s) as client:

        def loaded() -> list[str]:
            response = client.get("/api/ps")
            response.raise_for_status()
            return [m["name"] for m in response.json()["models"]]

        try:
            names = loaded()
            for name in names:
                body = {"model": name, "keep_alive": 0}
                client.post("/api/generate", json=body).raise_for_status()
            deadline = time.monotonic() + timeout_s
            while remaining := loaded():
                if time.monotonic() > deadline:
                    raise RuntimeError(f"models still loaded: {', '.join(remaining)}")
                time.sleep(0.2)
        except httpx.HTTPError as exc:
            raise RuntimeError(f"Ollama not reachable at {url}: {exc}") from exc
    return names


def llm_gpu_fraction(url: str, model: str, transport: httpx.BaseTransport | None = None) -> float:
    """Share of the loaded model that sits on the GPU, from /api/ps."""
    with httpx.Client(base_url=url, transport=transport, timeout=10.0) as client:
        response = client.get("/api/ps")
        response.raise_for_status()
    for entry in response.json()["models"]:
        if entry["name"] in (model, f"{model}:latest"):
            return entry["size_vram"] / entry["size"]
    raise RuntimeError(f"model {model} is not loaded")
