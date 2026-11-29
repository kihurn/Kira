from collections.abc import Iterator
from pathlib import Path

import numpy as np

from va_bakeoff.tts.chatterbox_adapter import resolve_ref

MODEL_NAME = "tts_models/multilingual/multi-dataset/xtts_v2"


class XttsAdapter:
    """XTTS-v2 through coqui-tts, streaming. voice_ref is a voice entry directory.

    The weights are under the Coqui Public Model License. The first load downloads them only
    once that licence is accepted: coqui-tts asks, or reads COQUI_TOS_AGREED=1.
    """

    name = "xtts-v2"
    streaming = True

    def __init__(self, device: str = "cuda"):
        self.device = device
        self.sample_rate = 24000
        self._model = None
        self._latents: dict[Path, tuple] = {}

    def load(self) -> None:
        from TTS.api import TTS

        self._model = TTS(MODEL_NAME).to(self.device).synthesizer.tts_model
        self.sample_rate = self._model.config.audio.output_sample_rate
        self._latents = {}

    def unload(self) -> None:
        import torch

        self._model = None
        self._latents = {}
        torch.cuda.empty_cache()

    def synthesize_stream(
        self, text: str, voice_ref: Path | None, style: str | None = None
    ) -> Iterator[np.ndarray]:
        ref = resolve_ref(voice_ref, style)
        if ref is None:
            raise ValueError("XTTS-v2 clones a voice: it needs a voice entry with ref.wav")
        config = self._model.config
        if ref not in self._latents:
            self._latents[ref] = self._model.get_conditioning_latents(
                audio_path=[str(ref)],
                gpt_cond_len=config.gpt_cond_len,
                gpt_cond_chunk_len=config.gpt_cond_chunk_len,
                max_ref_length=config.max_ref_len,
                sound_norm_refs=config.sound_norm_refs,
            )
        gpt_cond_latent, speaker_embedding = self._latents[ref]
        chunks = self._model.inference_stream(
            text,
            "en",
            gpt_cond_latent,
            speaker_embedding,
            temperature=config.temperature,
            length_penalty=config.length_penalty,
            repetition_penalty=config.repetition_penalty,
            top_k=config.top_k,
            top_p=config.top_p,
        )
        for chunk in chunks:
            yield chunk.cpu().numpy().reshape(-1).astype(np.float32)
