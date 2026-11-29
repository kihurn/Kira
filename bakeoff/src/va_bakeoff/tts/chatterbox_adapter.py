from collections.abc import Iterator
from pathlib import Path

import numpy as np


def resolve_ref(voice_dir: Path | None, style: str | None) -> Path | None:
    """ref_<style>.wav if present, else ref.wav. None means the model's built-in voice."""
    if voice_dir is None:
        return None
    if style and (styled := voice_dir / f"ref_{style}.wav").is_file():
        return styled
    ref = voice_dir / "ref.wav"
    if not ref.is_file():
        raise FileNotFoundError(f"voice entry has no ref.wav: {ref}")
    return ref


class ChatterboxTurboAdapter:
    """voice_ref is a voice entry directory. Inline tags such as [laugh] go through as text."""

    name = "chatterbox-turbo"
    streaming = False  # the library returns the whole utterance at once

    def __init__(self, device: str = "cuda"):
        self.device = device
        self.sample_rate = 24000
        self._model = None
        self._conds = {}

    def load(self) -> None:
        from chatterbox.tts_turbo import ChatterboxTurboTTS

        self._model = ChatterboxTurboTTS.from_pretrained(self.device)
        self.sample_rate = self._model.sr
        self._conds = {None: self._model.conds}

    def unload(self) -> None:
        import torch

        self._model = None
        self._conds = {}
        torch.cuda.empty_cache()

    def synthesize_stream(
        self, text: str, voice_ref: Path | None, style: str | None = None
    ) -> Iterator[np.ndarray]:
        ref = resolve_ref(voice_ref, style)
        if ref not in self._conds:
            self._model.prepare_conditionals(str(ref))
            self._conds[ref] = self._model.conds
        self._model.conds = self._conds[ref]
        wav = self._model.generate(text)
        yield wav.squeeze(0).numpy().astype(np.float32)
