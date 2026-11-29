"""va-tts-bench: TTFA, RTF and peak VRAM of one TTS adapter while the LLM generates."""

import argparse
import itertools
import json
import os
import tempfile
import threading
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import asdict
from functools import partial
from pathlib import Path

import numpy as np
import soundfile as sf

from va_bakeoff.config import BakeoffSettings
from va_bakeoff.load import LLMLoad, llm_gpu_fraction, unload_all_models
from va_bakeoff.measure import TTSMeasurement, measure_tts
from va_bakeoff.stt.whisper_adapter import WhisperAdapter
from va_bakeoff.tts.base import TTSAdapter
from va_bakeoff.tts.chatterbox_adapter import ChatterboxTurboAdapter
from va_bakeoff.tts.kokoro_adapter import KokoroAdapter
from va_bakeoff.tts.voxcpm_adapter import VoxCPMAdapter
from va_bakeoff.tts.xtts_adapter import XttsAdapter
from va_bakeoff.vram import VramSampler, read_vram

ADAPTERS: dict[str, Callable[[], TTSAdapter]] = {
    "kokoro": KokoroAdapter,
    "chatterbox-turbo": ChatterboxTurboAdapter,
    "voxcpm15": VoxCPMAdapter,
    "xtts-v2": XttsAdapter,
}

PHRASES = [
    "Oh, you did.",
    "Yeah, that makes sense.",
    "Hmm, let me think about that.",
    "No way, really?",
    "Okay, I'll remember that.",
    "That's not quite what I meant.",
    "The shop in Cheras closes at nine.",
    "I can look that up for you.",
    "Sounds like you had a long day.",
    "Sure, give me a second.",
]


def run_phrases(
    adapter: TTSAdapter,
    voice_dir: Path | None,
    runs: int,
    clock: Callable[[], float] = time.perf_counter,
) -> list[TTSMeasurement]:
    phrases = itertools.islice(itertools.cycle(PHRASES), runs)
    return [measure_tts(adapter, text, voice_dir, clock=clock)[0] for text in phrases]


def summarize(
    measurements: list[TTSMeasurement],
    peak_used_mib: int,
    llm_gpu_fraction: float,
    settings: BakeoffSettings,
) -> dict:
    """TTFA is gated on the median. RTF is gated on p95, because stutter is never acceptable."""
    ttfa = [m.ttfa_s for m in measurements]
    rtf = [m.rtf for m in measurements]
    result = {
        "ttfa_p50_s": float(np.percentile(ttfa, 50)),
        "ttfa_p95_s": float(np.percentile(ttfa, 95)),
        "rtf_p50": float(np.percentile(rtf, 50)),
        "rtf_p95": float(np.percentile(rtf, 95)),
        "peak_used_mib": peak_used_mib,
        "llm_gpu_fraction": llm_gpu_fraction,
    }
    result["gates"] = {
        "ttfa": result["ttfa_p50_s"] <= settings.ttfa_max_s,
        "rtf": result["rtf_p95"] <= settings.rtf_max,
        "vram": peak_used_mib <= settings.vram_limit_mib,
        # an LLM partly on the CPU would make the VRAM figure fit falsely
        "llm_on_gpu": llm_gpu_fraction >= 0.999,
    }
    result["passed"] = all(result["gates"].values())
    return result


def write_result(out_dir: Path, adapter: str, entry: str, result: dict) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"tts_{adapter}_{entry}.json"
    path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return path


@contextmanager
def stt_busy(stt: WhisperAdapter, wav: Path):
    """Transcribe in a loop on a second thread."""
    stop = threading.Event()
    errors: list[BaseException] = []

    def loop() -> None:
        try:
            while not stop.is_set():
                stt.transcribe(wav, [])
        except RuntimeError as exc:
            errors.append(exc)

    thread = threading.Thread(target=loop, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()
    if errors:
        raise RuntimeError(f"STT failed while busy: {errors[0]}")


@contextmanager
def abort_after(seconds: float, abort: Callable[[], None]):
    """Calls abort from a timer thread if the block is still running after `seconds`."""
    timer = threading.Timer(seconds, abort)
    timer.daemon = True
    timer.start()
    try:
        yield
    finally:
        timer.cancel()


def _give_up(url: str, seconds: float) -> None:
    # when the models overflow the card, Windows pages GPU memory and a phrase takes minutes
    print(
        f"ABORT: no result after {seconds:.0f} s, GPU memory used {read_vram()[0]} MiB",
        flush=True,
    )
    try:
        unload_all_models(url)
    finally:
        os._exit(2)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adapter", required=True, choices=sorted(ADAPTERS))
    parser.add_argument("--voice-entry", type=Path, help="directory holding ref.wav")
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--timeout-s", type=float, default=300.0, help="limit for the GPU runs")
    args = parser.parse_args()
    settings = BakeoffSettings()
    entry = args.voice_entry.name if args.voice_entry else "builtin"

    free_before_unload = read_vram()[1]
    unloaded = unload_all_models(settings.ollama_url)
    clean_used, clean_free = read_vram()
    print(f"free VRAM {free_before_unload} -> {clean_free} MiB after unloading {unloaded}")

    stt = WhisperAdapter()
    stt.load()
    adapter = ADAPTERS[args.adapter]()
    adapter.load()
    # warm-up, not measured: the first run pays for CUDA kernel setup and voice conditioning
    _, wav = measure_tts(adapter, PHRASES[0], args.voice_entry)
    with tempfile.TemporaryDirectory() as tmp:
        clip = Path(tmp) / "clip.wav"
        sf.write(clip, wav, adapter.sample_rate)
        stt.transcribe(clip, [])
        resident_used = read_vram()[0]
        give_up = partial(_give_up, settings.ollama_url, args.timeout_s)
        try:
            with (
                abort_after(args.timeout_s, give_up),
                VramSampler() as vram,
                LLMLoad(settings) as load,
            ):
                start = time.perf_counter()
                tokens_at_start = load.tokens_generated
                measurements = run_phrases(adapter, args.voice_entry, args.runs)
                tokens_per_s = (load.tokens_generated - tokens_at_start) / (
                    time.perf_counter() - start
                )
                # gate on the worst case: STT, LLM and TTS all generating at once
                with VramSampler() as busy, stt_busy(stt, clip):
                    busy_measurements = run_phrases(adapter, args.voice_entry, args.runs)
                gpu_fraction = llm_gpu_fraction(settings.ollama_url, settings.llm_model)
        finally:
            unload_all_models(settings.ollama_url)

    peak = max(vram.peak_used_mib, busy.peak_used_mib)
    result = {
        "adapter": args.adapter,
        "adapter_name": adapter.name,
        "voice_entry": entry,
        "streaming": adapter.streaming,
        "runs": args.runs,
        "llm_model": settings.llm_model,
        "llm_num_ctx": settings.llm_num_ctx,
        "llm_tokens_per_s": round(tokens_per_s, 1),
        "stt_model": stt.name,
        **summarize(measurements, peak, gpu_fraction, settings),
        "all_generating": {
            "ttfa_p50_s": float(np.percentile([m.ttfa_s for m in busy_measurements], 50)),
            "rtf_p95": float(np.percentile([m.rtf for m in busy_measurements], 95)),
            "peak_used_mib": busy.peak_used_mib,
        },
        "vram": {
            "free_before_unload_mib": free_before_unload,
            "clean_used_mib": clean_used,
            "clean_free_mib": clean_free,
            "stt_tts_resident_used_mib": resident_used,
            "free_after_run_mib": read_vram()[1],
            "sampler": vram.report(),
        },
        "measurements": [asdict(m) for m in measurements],
    }
    path = write_result(settings.out_dir, args.adapter, entry, result)
    print(json.dumps({k: v for k, v in result.items() if k != "measurements"}, indent=2))
    print(f"peak VRAM {peak} MiB; wrote {path}")
