import dataclasses
import itertools
import json
from collections import Counter
from typing import ClassVar

import numpy as np
import pytest
import soundfile as sf
import yaml
from fastapi.testclient import TestClient

from va_bakeoff.blind.generate import generate
from va_bakeoff.blind.manifest import Manifest, TrialKey, build_trials, load_manifest
from va_bakeoff.blind.score import anchor_report, score
from va_bakeoff.blind.server import create_app

CONTEXTS = ["good_news", "corrected", "skeptical"]


def manifest(anchors=()) -> Manifest:
    return Manifest.model_validate(
        {
            "sentences": ["Oh, you did.", "I see.", "Right."],
            "contexts": {c: {"prompt_context": f"about {c}", "style": None} for c in CONTEXTS},
            "entries": [
                {"id": "alpha", "adapter": "fake", "voice_dir": None},
                {"id": "beta", "adapter": "fake", "voice_dir": None},
            ],
            "anchors": list(anchors),
        }
    )


ANCHOR = {"id": "human1", "wav": "a.wav", "sentence": 0, "context": "good_news", "entry": "beta"}


def test_trials_hide_labels():
    trials, key = build_trials(manifest([ANCHOR]), seed=1)

    assert len(trials) == 2 * 9 + 1
    assert [f.name for f in dataclasses.fields(trials[0])] == ["clip_id", "wav_path"]
    shown = " ".join(f"{t.clip_id} {t.wav_path}" for t in trials)
    for secret in [*CONTEXTS, "alpha", "beta", "human1"]:
        assert secret not in shown
    assert set(key) == {t.clip_id for t in trials}
    assert Counter(k.entry_id for k in key.values()) == {"alpha": 9, "beta": 9, "human1": 1}


def test_clips_of_one_voice_are_presented_together():
    trials, key = build_trials(manifest([ANCHOR]), seed=3)

    voices = ["beta" if key[t.clip_id].is_anchor else key[t.clip_id].entry_id for t in trials]
    changes = sum(a != b for a, b in itertools.pairwise(voices))
    assert changes == 1
    assert [t.clip_id[0] for t in trials] == sorted(t.clip_id[0] for t in trials)


def test_seeded_shuffle_reproducible():
    first = build_trials(manifest(), seed=7)

    assert build_trials(manifest(), seed=7) == first
    assert build_trials(manifest(), seed=8)[1] != first[1]


def test_manifest_rejects_unknown_anchor_context():
    with pytest.raises(ValueError, match="unknown context"):
        manifest([{**ANCHOR, "context": "angry"}])


def answers(correct: int, ratings: list[int | None], human: bool = False):
    key, responses = {}, {}
    for i, rating in enumerate(ratings):
        clip = f"A{i:02d}"
        key[clip] = TrialKey("alpha", i % 3, CONTEXTS[i % 3], False)
        label = CONTEXTS[i % 3] if i < correct else CONTEXTS[(i + 1) % 3]
        responses[clip] = {"context": label, "same_person": rating, "human": human}
    return responses, key


@pytest.mark.parametrize(
    ("correct", "ratings", "passed"),
    [
        (7, [None] + [4] * 8, True),
        (6, [None] + [5] * 8, False),
        (9, [None] + [4] * 7 + [3], False),
    ],
)
def test_score_pass_rule(correct, ratings, passed):
    result = score(*answers(correct, ratings))["alpha"]

    assert (result.correct, result.total, result.passed) == (correct, 9, passed)


def test_unanswered_clips_cannot_pass():
    responses, key = answers(9, [None] + [5] * 8)
    del responses["A08"]

    assert score(responses, key)["alpha"].passed is False


def test_anchor_report_rates():
    responses, key = answers(9, [None] + [5] * 8)
    responses["A00"]["human"] = True
    for clip, human in [("B00", True), ("B01", False)]:
        key[clip] = TrialKey("human1", 0, "good_news", True)
        responses[clip] = {"context": "good_news", "same_person": 3, "human": human}

    report = anchor_report(responses, key)

    assert report["anchor_human_rate"] == pytest.approx(0.5)
    assert report["synthetic_human_rate"] == pytest.approx(1 / 9)
    assert report["by_entry"] == {"alpha": pytest.approx(1 / 9)}
    assert "human1" not in score(responses, key)


class ToneAdapter:
    sample_rate = 24000
    calls: ClassVar[list] = []

    def load(self): ...

    def unload(self): ...

    def synthesize_stream(self, text, voice_ref, style=None):
        self.calls.append((text, voice_ref, style))
        yield np.full(2400, 0.01, dtype=np.float32)


def test_generate_writes_clips_at_one_level(tmp_path):
    anchor_wav = tmp_path / "anchor.wav"
    sf.write(anchor_wav, 0.5 * np.sin(np.linspace(0, 600, 4800)), 48000)
    path = tmp_path / "manifest.yaml"
    spec = manifest([{**ANCHOR, "wav": str(anchor_wav)}]).model_dump(mode="json")
    path.write_text(yaml.safe_dump(spec), encoding="utf-8")
    out = tmp_path / "blind"

    generate(load_manifest(path), out, seed=1, adapters={"fake": ToneAdapter})

    trials = json.loads((out / "trials.json").read_text())["trials"]
    assert len(trials) == 19
    assert len(json.loads((out / "key.json").read_text())) == 19
    for trial in trials:
        wav, rate = sf.read(out / trial["wav_path"])
        assert rate == 24000
        assert np.sqrt(np.mean(wav**2)) == pytest.approx(10 ** (-23 / 20), rel=0.05)


def test_generate_keeps_existing_answers(tmp_path):
    (tmp_path / "responses.json").write_text("{}")

    with pytest.raises(RuntimeError, match="responses.json"):
        generate(manifest(), tmp_path, seed=1, adapters={"fake": ToneAdapter})


@pytest.fixture
def blind_dir(tmp_path):
    trials = [{"clip_id": "A01", "wav_path": "A01.wav"}]
    contexts = {c: f"about {c}" for c in CONTEXTS}
    (tmp_path / "trials.json").write_text(json.dumps({"contexts": contexts, "trials": trials}))
    (tmp_path / "key.json").write_text('{"A01": "secret"}')
    sf.write(tmp_path / "A01.wav", np.zeros(100), 24000)
    return tmp_path


def test_responses_upsert_on_refresh(blind_dir):
    answer = {"clip_id": "A01", "context": "corrected", "same_person": None, "human": False}
    TestClient(create_app(blind_dir)).post("/api/response", json=answer).raise_for_status()

    refreshed = TestClient(create_app(blind_dir))
    assert refreshed.get("/api/state").json()["responses"]["A01"]["context"] == "corrected"
    refreshed.post("/api/response", json={**answer, "context": "skeptical"}).raise_for_status()

    saved = json.loads((blind_dir / "responses.json").read_text())
    assert saved == {"A01": {"context": "skeptical", "same_person": None, "human": False}}


@pytest.mark.parametrize(
    "bad",
    [{"clip_id": "Z99"}, {"context": "angry"}, {"same_person": 6}],
)
def test_server_rejects_bad_answers(blind_dir, bad):
    answer = {"clip_id": "A01", "context": "corrected", "same_person": 3, "human": False}

    response = TestClient(create_app(blind_dir)).post("/api/response", json={**answer, **bad})

    assert response.status_code == 422
    assert not (blind_dir / "responses.json").exists()


def test_server_serves_page_and_clips_but_not_the_key(blind_dir):
    client = TestClient(create_app(blind_dir))

    assert "<audio" in client.get("/").text
    assert client.get("/api/clip/A01").headers["content-type"].startswith("audio/")
    assert client.get("/api/clip/key.json").status_code == 404
    assert "secret" not in client.get("/api/state").text
