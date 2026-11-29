"""va-stt-record: read each sentence aloud into out/stt/<n>.wav. Existing takes are kept."""

import argparse
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf
import yaml

from va_bakeoff.config import BakeoffSettings
from va_bakeoff.stt.metrics import name_count

RATE = 16000
SENTENCE_FILE = Path(__file__).parents[3] / "stt_sentences.yaml"


@dataclass
class Sentence:
    text: str
    names: list[str]


# the user's own names go here: bakeoff/data/ is git-ignored and the repository is public
LOCAL_SENTENCE_FILE = SENTENCE_FILE.parent / "data" / "stt_sentences.yaml"


def sentence_file(local: Path = LOCAL_SENTENCE_FILE) -> Path:
    return local if local.is_file() else SENTENCE_FILE


def load_sentences(path: Path | None = None) -> list[Sentence]:
    path = path or sentence_file()
    sentences = [Sentence(**item) for item in yaml.safe_load(path.read_text(encoding="utf-8"))]
    for n, sentence in enumerate(sentences, 1):
        for name in sentence.names:
            # a name the scorer cannot find would silently drop out of the error rate
            if not name_count(name, sentence.text):
                raise ValueError(f"{path}, sentence {n}: the name {name!r} is not in its text")
    return sentences


def record_all(
    sentences: list[Sentence],
    out: Path,
    record: Callable[[], np.ndarray],
    ask: Callable[[str], object],
    rate: int = RATE,
) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for n, sentence in enumerate(sentences, 1):
        path = out / f"{n}.wav"
        if path.exists():
            continue
        prompt = f"\n[{n}/{len(sentences)}] {sentence.text}\nEnter to start recording. "
        while True:
            ask(prompt)
            wav = record()
            if wav.size >= rate // 2 and np.abs(wav).max() > 0.01:
                break
            prompt = f"\nThat take was silent or too short. Again:\n{sentence.text}\nEnter. "
        sf.write(path, wav, rate)


def input_rate(sounddevice, device: int | None) -> int:
    """16 kHz if the device takes it. Some drivers (WDM-KS) do not resample."""
    try:
        sounddevice.check_input_settings(
            device=device, samplerate=RATE, channels=1, dtype="float32"
        )
    except sounddevice.PortAudioError:
        return int(sounddevice.query_devices(device, "input")["default_samplerate"])
    return RATE


def microphone(device: int | None, rate: int) -> Callable[[], np.ndarray]:
    import sounddevice

    def record() -> np.ndarray:
        blocks = []

        def keep(data, frames, time, status) -> None:
            blocks.append(data[:, 0].copy())

        with sounddevice.InputStream(
            samplerate=rate, channels=1, dtype="float32", device=device, callback=keep
        ):
            input("Recording... Enter to stop. ")
        return np.concatenate(blocks) if blocks else np.zeros(0, dtype=np.float32)

    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", type=int, help="input device number")
    parser.add_argument("--list-devices", action="store_true")
    args = parser.parse_args()
    import sounddevice

    if args.list_devices:
        print(sounddevice.query_devices())
        return
    print("Microphone:", sounddevice.query_devices(args.device, "input")["name"])
    print("Sentences:", sentence_file())
    out = BakeoffSettings(llm_model="unused").out_dir / "stt"
    rate = input_rate(sounddevice, args.device)
    record_all(load_sentences(), out, microphone(args.device, rate), input, rate)
    print(f"\nDone. Recordings are in {out}. To redo one, delete its wav and run this again.")
