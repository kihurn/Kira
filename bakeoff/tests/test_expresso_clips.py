import io
import sys
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import soundfile as sf
import yaml

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))

from expresso_clips import extract, index

from va_bakeoff.blind.manifest import load_manifest

TEMPLATE = Path(__file__).parents[1] / "blind_manifest.yaml"
RATE = 48000


def row(clip_id: str, text: str, seconds: float) -> dict:
    buffer = io.BytesIO()
    sf.write(buffer, np.full(int(seconds * RATE), 0.1), RATE, format="WAV")
    audio = {"bytes": buffer.getvalue(), "path": f"{clip_id}.wav"}
    return {"id": clip_id, "text": text, "audio": audio}


def dataset(folder: Path, sad_lines: int = 6) -> Path:
    rows = []
    for speaker in ("ex01", "ex02", "ex04"):
        for style, lines in [("default", 6), ("happy", 6), ("sad", sad_lines), ("confused", 6)]:
            rows += [
                # as in the real data: one speaker says a line in every style, nobody else says it
                row(f"{speaker}_{style}_{n:05d}", f"{speaker} reads line number {n}.", 3.5)
                for n in range(lines)
            ]
        rows.append(row(f"{speaker}_default_emphasis_00099", "Stressed words here now.", 12.0))
    folder.mkdir()
    pq.write_table(pa.Table.from_pylist(rows), folder / "train-00000.parquet")
    return folder


def seconds(path: Path) -> float:
    return sf.info(path).duration


def test_extract_writes_reference_clips_and_manifest(tmp_path):
    manifest_path = extract(
        dataset(tmp_path / "data"), tmp_path / "voices", tmp_path / "out", TEMPLATE
    )

    for speaker in ("ex02", "ex04"):
        voice = tmp_path / "voices" / f"expresso_{speaker}"
        for name in ("ref.wav", "ref_happy.wav", "ref_sad.wav", "ref_confused.wav"):
            assert 10.0 <= seconds(voice / name) <= 15.0, name
            # the transcript of exactly what the clip says, for adapters that need it
            words = (voice / name).with_suffix(".txt").read_text(encoding="utf-8")
            assert words.count(f"{speaker} reads line number") == 3, name
    assert not (tmp_path / "voices" / "expresso_ex01").exists()

    manifest = load_manifest(manifest_path)
    assert len(manifest.sentences) == len(set(manifest.sentences)) == 3
    assert len(manifest.anchors) == 6
    for anchor in manifest.anchors:
        assert anchor.wav.is_file()
        assert anchor.entry.endswith(anchor.id.split("-")[1])
    # a speaker with several entries gets its recordings spread over their blocks
    assert len({a.entry for a in manifest.anchors}) == 4
    # each speaker's three recordings of one sentence, one per context, in that speaker's block
    assert {(a.sentence, a.context, a.id) for a in manifest.anchors} == {
        (sentence, context, f"human-{speaker}-{context}")
        for sentence, speaker in enumerate(("ex02", "ex04"))
        for context in ("good_news", "corrected", "skeptical")
    }
    for anchor in manifest.anchors:
        speaker = anchor.id.split("-")[1]
        assert manifest.sentences[anchor.sentence].startswith(speaker)


def test_ids_used_by_more_than_one_recording_are_ignored(tmp_path):
    folder = dataset(tmp_path / "data")
    # the real data reuses a few ids for long passages
    extra = [row("ex02_default_00000", "A very long passage that reuses an id.", 1.0)]
    pq.write_table(pa.Table.from_pylist(extra), folder / "train-00001.parquet")

    clips = index(sorted(folder.glob("*.parquet")))

    assert "ex02_default_00000" not in clips[("ex02", "default")]
    assert "ex02_default_00001" in clips[("ex02", "default")]


def test_anchor_recordings_are_not_in_the_reference_clips(tmp_path):
    extract(dataset(tmp_path / "data", sad_lines=3), tmp_path / "voices", tmp_path / "o", TEMPLATE)

    # three sad lines, one used as an anchor, leave 7 s: too short for a style clip
    voice = tmp_path / "voices" / "expresso_ex02"
    assert not (voice / "ref_sad.wav").exists()
    assert (voice / "ref.wav").exists()


def test_missing_shared_sentences_is_an_error(tmp_path):
    with pytest.raises(RuntimeError, match="sad"):
        extract(dataset(tmp_path / "data", sad_lines=0), tmp_path / "v", tmp_path / "o", TEMPLATE)


def test_empty_data_folder_is_an_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="parquet"):
        extract(tmp_path, tmp_path / "v", tmp_path / "o", TEMPLATE)


def test_manifest_keeps_template_entries(tmp_path):
    path = extract(dataset(tmp_path / "data"), tmp_path / "voices", tmp_path / "o", TEMPLATE)

    template = yaml.safe_load(TEMPLATE.read_text(encoding="utf-8"))
    assert yaml.safe_load(path.read_text(encoding="utf-8"))["entries"] == template["entries"]
