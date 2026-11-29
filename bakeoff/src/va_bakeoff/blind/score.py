"""Scores the blind test. responses: clip_id -> {context, same_person, human}."""

from collections import defaultdict
from dataclasses import dataclass
from statistics import mean

from va_bakeoff.blind.manifest import TrialKey


@dataclass
class EntryScore:
    correct: int
    total: int
    same_person_mean: float
    passed: bool


def score(responses: dict, key: dict[str, TrialKey]) -> dict[str, EntryScore]:
    """Pass: every clip answered, 7 of 9 contexts right, mean "same person" of 4.0 or more."""
    clips = defaultdict(list)
    for clip_id, trial in key.items():
        if not trial.is_anchor:
            clips[trial.entry_id].append((trial, responses.get(clip_id)))
    scores = {}
    for entry_id, answered in clips.items():
        correct = sum(r is not None and r["context"] == t.context for t, r in answered)
        # the first clip of a voice has nothing to compare against, so it has no rating
        ratings = [r["same_person"] for _, r in answered if r and r["same_person"] is not None]
        same = mean(ratings) if ratings else 0.0
        total = len(answered)
        passed = (
            all(r is not None for _, r in answered) and correct * 9 >= total * 7 and same >= 4.0
        )
        scores[entry_id] = EntryScore(correct, total, float(same), passed)
    return scores


def anchor_report(responses: dict, key: dict[str, TrialKey]) -> dict:
    """How often real recordings and synthetic clips were marked as a real human."""
    anchors, synthetic = [], defaultdict(list)
    for clip_id, response in responses.items():
        trial = key[clip_id]
        (anchors if trial.is_anchor else synthetic[trial.entry_id]).append(response["human"])

    def rate(marks: list) -> float | None:
        return sum(marks) / len(marks) if marks else None

    every = [mark for marks in synthetic.values() for mark in marks]
    return {
        "anchor_human_rate": rate(anchors),
        "synthetic_human_rate": rate(every),
        "anchors_answered": len(anchors),
        "synthetic_answered": len(every),
        "by_entry": {entry: rate(marks) for entry, marks in synthetic.items()},
    }
