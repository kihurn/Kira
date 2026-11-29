"""Cut voice reference clips and blind-test anchors from Expresso read speech (CC BY-NC 4.0).

Input: the parquet copy of the read speech (Hugging Face ylacombe/expresso, folder read/).
Output: bakeoff/voices/expresso_<speaker>/ref*.wav, anchor WAVs, and a blind-test manifest.
"""

import argparse
import io
from collections import Counter
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import soundfile as sf
import yaml

SPEAKERS = ("ex02", "ex04")
CALM = ("default", "default_longform")
MIN_S, MAX_S, GAP_S = 10.0, 15.0, 0.25


def index(files: list[Path]) -> dict[tuple[str, str], dict[str, str]]:
    """(speaker, style) -> {clip id: text}, read without the audio."""
    rows = [
        row for file in files for row in pq.read_table(file, columns=["id", "text"]).to_pylist()
    ]
    # a few long passages reuse an id, which would pair one recording with another's text
    count = Counter(row["id"] for row in rows)
    clips: dict[tuple[str, str], dict[str, str]] = {}
    for row in rows:
        if count[row["id"]] == 1:
            parts = row["id"].split("_")  # ex02_default_longform_00001
            key = (parts[0], "_".join(parts[1:-1]))
            clips.setdefault(key, {})[row["id"]] = row["text"]
    return clips


def load_audio(files: list[Path], ids: set[str]) -> dict[str, tuple[np.ndarray, int]]:
    audio = {}
    for file in files:
        table = pq.read_table(file, columns=["id", "audio"], filters=[("id", "in", list(ids))])
        for row in table.to_pylist():
            audio[row["id"]] = sf.read(io.BytesIO(row["audio"]["bytes"]), dtype="float32")
    return audio


def pick_sentences(clips: dict, styles: list[str]) -> list[tuple[str, str, dict[str, str]]]:
    """One (text, speaker, style -> clip id) per context.

    The speakers read almost entirely different sentences, but each reads the same one in every
    style. So there is one sentence per speaker, with a real recording for every context, and
    the first speaker supplies the remaining sentences.
    """
    picked: list[tuple[str, str, dict[str, str]]] = []
    wanted = SPEAKERS + SPEAKERS[:1] * (len(styles) - len(SPEAKERS))
    for speaker in wanted:
        by_style = [
            {text: clip_id for clip_id, text in sorted(clips.get((speaker, style), {}).items())}
            for style in styles
        ]
        used = {text for text, _, _ in picked}
        shared = [
            text
            for text in by_style[0]
            if text not in used
            and 3 <= len(text.split()) <= 14
            and all(text in texts for texts in by_style)
        ]
        if not shared:
            raise RuntimeError(f"{speaker}: no unused sentence recorded in all of {styles}")
        ids = {style: texts[shared[0]] for style, texts in zip(styles, by_style, strict=True)}
        picked.append((shared[0], speaker, ids))
    return picked


def build_reference(
    candidates: dict[str, str], files: list[Path]
) -> tuple[np.ndarray, int, str] | None:
    """Join whole utterances, in order, into one 10 to 15 s clip with its transcript.

    candidates: clip id -> text. None if there is too little speech.
    """
    ids = list(candidates)
    words: list[str] = []
    parts: list[np.ndarray] = []
    total = 0.0
    for start in range(0, len(ids), 20):
        batch = ids[start : start + 20]
        audio = load_audio(files, set(batch))
        for clip_id in batch:
            wav, rate = audio[clip_id]
            added = len(wav) / rate + (GAP_S if parts else 0.0)
            if total + added > MAX_S:
                continue
            if parts:
                parts.append(np.zeros(int(GAP_S * rate), dtype=np.float32))
            parts.append(wav)
            words.append(candidates[clip_id])
            total += added
            if total >= MIN_S:
                return np.concatenate(parts), rate, " ".join(words)
    return None


def extract(data: Path, voices: Path, out: Path, template: Path) -> Path:
    """Writes the clips and returns the path of the filled-in blind-test manifest."""
    files = sorted(data.rglob("*.parquet"))
    if not files:
        raise FileNotFoundError(f"no .parquet file under {data}")
    manifest = yaml.safe_load(template.read_text(encoding="utf-8"))
    contexts = list(manifest["contexts"])
    styles = [manifest["contexts"][c]["style"] for c in contexts]
    clips = index(files)
    sentences = pick_sentences(clips, styles)
    sentence_texts = {text for text, _, _ in sentences}

    out.mkdir(parents=True, exist_ok=True)
    manifest["sentences"] = [text for text, _, _ in sentences]
    manifest["anchors"] = []
    entries_of: dict[str, list[str]] = {}
    for e in manifest["entries"]:
        if e["voice_dir"]:
            entries_of.setdefault(Path(e["voice_dir"]).name, []).append(e["id"])
    # real recordings: the first sentence of each speaker, in all contexts
    anchored = list(enumerate(sentences[: len(SPEAKERS)]))
    audio = load_audio(files, {i for _, (_, _, ids) in anchored for i in ids.values()})
    for sentence, (_, speaker, ids) in anchored:
        blocks = entries_of.get(f"expresso_{speaker}", [None])
        for number, (context, style) in enumerate(zip(contexts, styles, strict=True)):
            path = out / f"{speaker}_{context}.wav"
            sf.write(path, *audio[ids[style]])
            manifest["anchors"].append(
                {
                    "id": f"human-{speaker}-{context}",
                    "wav": path.as_posix(),
                    "sentence": sentence,
                    "context": context,
                    "entry": blocks[number % len(blocks)],
                }
            )

    for speaker in SPEAKERS:
        folder = voices / f"expresso_{speaker}"
        folder.mkdir(parents=True, exist_ok=True)
        wanted = {"ref.wav": CALM} | {f"ref_{style}.wav": (style,) for style in styles}
        for name, from_styles in wanted.items():
            # a reference never says a test sentence, so the clone cannot copy its delivery
            candidates = {
                clip_id: text
                for style in from_styles
                for clip_id, text in sorted(clips.get((speaker, style), {}).items())
                if text not in sentence_texts
            }
            reference = build_reference(candidates, files)
            if reference is None:
                if name == "ref.wav":
                    raise RuntimeError(f"{speaker}: not enough calm speech for a 10 s reference")
                print(f"{speaker}: no {name}, too little speech in that style")
                continue
            wav, rate, words = reference
            sf.write(folder / name, wav, rate)
            (folder / name).with_suffix(".txt").write_text(words + "\n", encoding="utf-8")
            print(f"{folder / name}: {len(wav) / rate:.1f} s")

    path = out / "blind_manifest.yaml"
    path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("bakeoff/data/expresso"))
    parser.add_argument("--voices", type=Path, default=Path("bakeoff/voices"))
    parser.add_argument("--out", type=Path, default=Path("bakeoff/data/anchors"))
    parser.add_argument("--template", type=Path, default=Path("bakeoff/blind_manifest.yaml"))
    args = parser.parse_args()
    path = extract(args.data, args.voices, args.out, args.template)
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
