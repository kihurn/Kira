"""va-stt-bench: name error rate, WER and latency of each STT adapter on the recordings."""

import argparse
import json
import tempfile
from collections.abc import Callable
from pathlib import Path

import numpy as np
import soundfile as sf

from va_bakeoff.config import BakeoffSettings
from va_bakeoff.load import unload_all_models
from va_bakeoff.stt.base import STTAdapter
from va_bakeoff.stt.metrics import name_error_rate, word_error_rate
from va_bakeoff.stt.record import Sentence, load_sentences
from va_bakeoff.stt.whisper_adapter import WhisperAdapter

ADAPTERS: dict[str, Callable[[], STTAdapter]] = {"whisper-large-v3-turbo": WhisperAdapter}


def _first_seconds(wav: Path, out: Path, seconds: float = 3.0) -> Path:
    """The first 3 s of a recording, zero-padded if shorter. The latency gate is on 3 s clips."""
    data, rate = sf.read(wav, dtype="float32")
    length = int(seconds * rate)
    clip = np.zeros(length, dtype=np.float32)
    clip[: min(length, len(data))] = data[:length]
    sf.write(out, clip, rate)
    return out


def bench(adapter: STTAdapter, sentences: list[Sentence], recordings: Path) -> dict:
    wavs = [recordings / f"{n}.wav" for n in range(1, len(sentences) + 1)]
    if missing := [wav.stem for wav in wavs if not wav.is_file()]:
        raise FileNotFoundError(f"no recording in {recordings} for: {', '.join(missing)}")
    names = list(dict.fromkeys(name for s in sentences for name in s.names))
    adapter.load()
    items = []
    with tempfile.TemporaryDirectory() as tmp:
        short = Path(tmp) / "short.wav"
        # warm-up, not measured
        adapter.transcribe(_first_seconds(wavs[0], short), names)
        for sentence, wav in zip(sentences, wavs, strict=True):
            text, _ = adapter.transcribe(wav, names)
            clip = Path(tmp) / f"{wav.stem}_3s.wav"
            _, latency = adapter.transcribe(_first_seconds(wav, clip), names)
            items.append({"ref": sentence.text, "hyp": text, "latency_3s_s": latency})
    refs, hyps = [i["ref"] for i in items], [i["hyp"] for i in items]
    return {
        "adapter": adapter.name,
        "sentences": len(items),
        "name_error_rate": name_error_rate(refs, hyps, names),
        "wer": word_error_rate(refs, hyps),
        "latency_p50_3s_s": float(np.median([i["latency_3s_s"] for i in items])),
        "items": items,
    }


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    settings = BakeoffSettings(llm_model="unused")
    try:
        unload_all_models(settings.ollama_url)
    except RuntimeError as exc:
        print(f"warning: could not unload Ollama models: {exc}")
    for key, make in ADAPTERS.items():
        result = bench(make(), load_sentences(), settings.out_dir / "stt")
        path = settings.out_dir / f"stt_{key}.json"
        path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps({k: v for k, v in result.items() if k != "items"}, indent=2))
        print(f"wrote {path}")
