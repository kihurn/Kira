"""va-blind-generate: synthesize every blind-test clip."""

import argparse
import dataclasses
import json
from collections.abc import Callable
from pathlib import Path

import numpy as np
import soundfile as sf

from va_bakeoff.blind.manifest import Manifest, build_trials, load_manifest
from va_bakeoff.config import BakeoffSettings
from va_bakeoff.load import unload_all_models
from va_bakeoff.tts.base import TTSAdapter
from va_bakeoff.tts.chatterbox_adapter import resolve_ref
from va_bakeoff.tts_bench import ADAPTERS

# written by scripts/expresso_clips.py, with the human anchor clips
FILLED_MANIFEST = Path("bakeoff/data/anchors/blind_manifest.yaml")
RATE = 24000
LEVEL = 10 ** (-23 / 20)  # RMS every clip is set to, so loudness does not give the human away


def prepare_clip(wav: np.ndarray, rate: int) -> np.ndarray:
    if wav.ndim > 1:
        wav = wav.mean(axis=1)
    wav = wav.astype(np.float32)
    if rate != RATE:
        import torch
        import torchaudio

        wav = torchaudio.functional.resample(torch.from_numpy(wav), rate, RATE).numpy()
    rms = float(np.sqrt(np.mean(wav**2)))
    if rms == 0:
        raise RuntimeError("clip is silent")
    return np.clip(wav * (LEVEL / rms), -1.0, 1.0)


def generate(
    manifest: Manifest,
    out: Path,
    seed: int,
    adapters: dict[str, Callable[[], TTSAdapter]],
) -> None:
    if (out / "responses.json").exists():
        raise RuntimeError(
            f"{out / 'responses.json'} holds answers for the current clips. "
            "Move it away before generating new ones."
        )
    # fail on bad input before loading any model
    for entry in manifest.entries:
        if entry.adapter not in adapters:
            raise ValueError(f"entry {entry.id}: unknown adapter {entry.adapter}")
        for context in manifest.contexts.values():
            resolve_ref(entry.voice_dir, context.style)
    for anchor in manifest.anchors:
        if not anchor.wav.is_file():
            raise FileNotFoundError(f"anchor {anchor.id}: no file {anchor.wav}")

    trials, key = build_trials(manifest, seed)
    out.mkdir(parents=True, exist_ok=True)
    clip_of = {trial_key: trial.wav_path for trial, trial_key in zip(trials, key.values())}
    entries = {e.id: e for e in manifest.entries}
    for name in {e.adapter for e in manifest.entries}:
        adapter = adapters[name]()
        adapter.load()
        for trial_key, wav_path in clip_of.items():
            entry = entries.get(trial_key.entry_id)
            if entry is None or entry.adapter != name:
                continue
            chunks = adapter.synthesize_stream(
                manifest.sentences[trial_key.sentence_idx],
                entry.voice_dir,
                manifest.contexts[trial_key.context].style,
            )
            wav = prepare_clip(np.concatenate(list(chunks)), adapter.sample_rate)
            sf.write(out / wav_path, wav, RATE)
        adapter.unload()
    for anchor in manifest.anchors:
        wav, rate = sf.read(anchor.wav, dtype="float32")
        wav_path = clip_of[next(k for k in key.values() if k.entry_id == anchor.id)]
        sf.write(out / wav_path, prepare_clip(wav, rate), RATE)

    shown = {
        "contexts": {name: c.prompt_context for name, c in manifest.contexts.items()},
        "trials": [dataclasses.asdict(t) for t in trials],
    }
    (out / "trials.json").write_text(json.dumps(shown, indent=2), encoding="utf-8")
    hidden = {clip_id: dataclasses.asdict(k) for clip_id, k in key.items()}
    (out / "key.json").write_text(json.dumps(hidden, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=FILLED_MANIFEST)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    # llm_model is not needed here
    settings = BakeoffSettings(llm_model="unused")
    try:
        unload_all_models(settings.ollama_url)
    except RuntimeError as exc:
        print(f"warning: could not unload Ollama models: {exc}")
    out = settings.out_dir / "blind"
    generate(load_manifest(args.manifest), out, args.seed, ADAPTERS)
    print(f"wrote clips to {out}")
