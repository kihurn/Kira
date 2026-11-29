import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from va_bakeoff.tts.base import TTSAdapter

AUDIBLE = 1e-3


@dataclass
class TTSMeasurement:
    ttfa_s: float
    audio_s: float
    wall_s: float
    rtf: float


def measure_tts(
    adapter: TTSAdapter,
    text: str,
    voice_ref: Path | None,
    style: str | None = None,
    clock: Callable[[], float] = time.perf_counter,
) -> tuple[TTSMeasurement, np.ndarray]:
    chunks = []
    ttfa = None
    start = clock()
    for chunk in adapter.synthesize_stream(text, voice_ref, style):
        if ttfa is None and chunk.size and np.abs(chunk).max() > AUDIBLE:
            ttfa = clock() - start
        chunks.append(chunk)
    wall = clock() - start
    if ttfa is None:
        raise RuntimeError(f"{adapter.name} produced no audible audio for {text!r}")
    wav = np.concatenate(chunks).astype(np.float32)
    audio = len(wav) / adapter.sample_rate
    return TTSMeasurement(ttfa, audio, wall, wall / audio), wav
