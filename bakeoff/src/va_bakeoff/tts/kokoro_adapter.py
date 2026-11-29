from collections.abc import Iterator
from pathlib import Path

import numpy as np

REPO_ID = "hexgrad/Kokoro-82M"


class KokoroAdapter:
    """Speed baseline. Fixed voices only, so voice_ref and style are ignored."""

    sample_rate = 24000
    streaming = True  # one chunk per sentence-sized segment

    def __init__(self, voice: str = "af_heart"):
        self.voice = voice
        self.name = f"kokoro-{voice}-fixed-voice"
        self._pipeline = None

    def load(self) -> None:
        from kokoro import KPipeline

        self._pipeline = KPipeline(lang_code="a", repo_id=REPO_ID, device="cuda")
        self._pipeline.load_voice(self.voice)

    def unload(self) -> None:
        import torch

        self._pipeline = None
        torch.cuda.empty_cache()

    def synthesize_stream(
        self, text: str, voice_ref: Path | None, style: str | None = None
    ) -> Iterator[np.ndarray]:
        for result in self._pipeline(text, voice=self.voice):
            yield result.audio.cpu().numpy().astype(np.float32)
