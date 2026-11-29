"""Cut voice reference clips and blind-test anchors from Expresso read speech (CC BY-NC 4.0).

Input: the parquet copy of the read speech (Hugging Face ylacombe/expresso, folder read/).
Output: bakeoff/voices/expresso_<speaker>/ref*.wav, anchor WAVs, and a blind-test manifest.
"""

import argparse
import io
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
    clips: dict[tuple[str, str], dict[str, str]] = {}
    for file in files:
        for row in pq.read_table(file, columns=["id", "text"]).to_pylist():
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


def pick_anchors(clips: dict, styles: list[str]) -> list[tuple[str, dict[str, str]]]:
    """One sentence per style that every speaker recorded in that style: (text, speaker->id)."""
    picked: list[tuple[str, dict[str, str]]] = []
    for style in styles:
        by_speaker = [
            {text: clip_id for clip_id, text in sorted(clips.get((s, style), {}).items())}
            for s in SPEAKERS
        ]
        used = {text for text, _ in picked}
        shared = sorted(
            text
            for text in set.intersection(*map(set, by_speaker))
            if text not in used and 3 <= len(text.split()) <= 14
        )
        if not shared:
            raise RuntimeError(f"no unused sentence recorded by {SPEAKERS} in style {style}")
        text = shared[0]
        picked.append((text, {s: ids[text] for s, ids in zip(SPEAKERS, by_speaker, strict=True)}))
    return picked


def build_reference(candidates: list[str], files: list[Path]) -> tuple[np.ndarray, int] | None:
    """Join whole utterances, in order, into one clip of 10 to 15 s. None if there is too little."""
    parts: list[np.ndarray] = []
    total = 0.0
    for start in range(0, len(candidates), 20):
        batch = candidates[start : start + 20]
        audio = load_audio(files, set(batch))
        for clip_id in batch:
            wav, rate = audio[clip_id]
            added = len(wav) / rate + (GAP_S if parts else 0.0)
            if total + added > MAX_S:
                continue
            if parts:
                parts.append(np.zeros(int(GAP_S * rate), dtype=np.float32))
            parts.append(wav)
            total += added
            if total >= MIN_S:
                return np.concatenate(parts), rate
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
    anchors = pick_anchors(clips, styles)
    anchor_texts = {text for text, _ in anchors}

    out.mkdir(parents=True, exist_ok=True)
    manifest["sentences"] = [text for text, _ in anchors]
    manifest["anchors"] = []
    entry_of = {Path(e["voice_dir"]).name: e["id"] for e in manifest["entries"] if e["voice_dir"]}
    audio = load_audio(files, {i for _, ids in anchors for i in ids.values()})
    for sentence, ((_, ids), context) in enumerate(zip(anchors, contexts, strict=True)):
        for speaker, clip_id in ids.items():
            path = out / f"{speaker}_{context}.wav"
            sf.write(path, *audio[clip_id])
            manifest["anchors"].append(
                {
                    "id": f"human-{speaker}-{context}",
                    "wav": path.as_posix(),
                    "sentence": sentence,
                    "context": context,
                    "entry": entry_of.get(f"expresso_{speaker}"),
                }
            )

    for speaker in SPEAKERS:
        folder = voices / f"expresso_{speaker}"
        folder.mkdir(parents=True, exist_ok=True)
        wanted = {"ref.wav": CALM} | {f"ref_{style}.wav": (style,) for style in styles}
        for name, from_styles in wanted.items():
            # a reference never says an anchor sentence, so the clone cannot copy its delivery
            candidates = [
                clip_id
                for style in from_styles
                for clip_id, text in sorted(clips.get((speaker, style), {}).items())
                if text not in anchor_texts
            ]
            reference = build_reference(candidates, files)
            if reference is None:
                if name == "ref.wav":
                    raise RuntimeError(f"{speaker}: not enough calm speech for a 10 s reference")
                print(f"{speaker}: no {name}, too little speech in that style")
                continue
            sf.write(folder / name, *reference)
            print(f"{folder / name}: {len(reference[0]) / reference[1]:.1f} s")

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
