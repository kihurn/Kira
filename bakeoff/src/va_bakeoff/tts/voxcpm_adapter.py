from collections.abc import Iterator
from pathlib import Path

import numpy as np

from va_bakeoff.tts.chatterbox_adapter import resolve_ref

MODEL_ID = "openbmb/VoxCPM1.5"
# diffusion steps per chunk. The library default of 10 ran at RTF 1.9 when streaming on the
# RTX 4070 SUPER with the LLM idle; 5 ran at 0.52 idle and 1.3 to 1.6 with the LLM generating.
TIMESTEPS = 5


def resolve_prompt(voice_dir: Path | None, style: str | None) -> tuple[Path | None, str | None]:
    """The reference clip and the words spoken in it (ref*.txt beside ref*.wav)."""
    wav = resolve_ref(voice_dir, style)
    if wav is None:
        return None, None
    transcript = wav.with_suffix(".txt")
    if not transcript.is_file():
        raise FileNotFoundError(f"VoxCPM needs the words of the clip: {transcript}")
    return wav, transcript.read_text(encoding="utf-8").strip()


class VoxCPMAdapter:
    """VoxCPM1.5, streaming. voice_ref is a voice entry directory with clips and transcripts."""

    name = "voxcpm1.5"
    streaming = True

    def __init__(self, device: str = "cuda"):
        self.device = device
        self.sample_rate = 44100
        self._model = None

    def load(self) -> None:
        from voxcpm import VoxCPM

        # optimize=True means torch.compile, which needs a C++ compiler on Windows
        self._model = VoxCPM.from_pretrained(
            MODEL_ID, load_denoiser=False, optimize=False, device=self.device
        )
        self.sample_rate = self._model.tts_model.sample_rate

    def unload(self) -> None:
        import torch

        self._model = None
        torch.cuda.empty_cache()

    def synthesize_stream(
        self, text: str, voice_ref: Path | None, style: str | None = None
    ) -> Iterator[np.ndarray]:
        wav, words = resolve_prompt(voice_ref, style)
        chunks = self._model.generate_streaming(
            text=text,
            prompt_wav_path=str(wav) if wav else None,
            prompt_text=words,
            inference_timesteps=TIMESTEPS,
            retry_badcase=False,  # not available while streaming
        )
        for chunk in chunks:
            yield np.asarray(chunk, dtype=np.float32)
