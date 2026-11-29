"""Blind-test manifest and the shuffled, unlabelled trial list built from it."""

import random
import string
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import BaseModel, model_validator


class Context(BaseModel):
    prompt_context: str
    style: str | None = None


class Entry(BaseModel):
    id: str
    adapter: str
    voice_dir: Path | None = None


class Anchor(BaseModel):
    """A real human recording of one sentence in one context."""

    id: str
    wav: Path
    sentence: int
    context: str
    entry: str | None = None  # play it among this entry's clips (same speaker)


class Manifest(BaseModel):
    sentences: list[str]
    contexts: dict[str, Context]
    entries: list[Entry]
    anchors: list[Anchor] = []

    @model_validator(mode="after")
    def check_references(self):
        ids = [e.id for e in self.entries] + [a.id for a in self.anchors]
        if len(ids) != len(set(ids)):
            raise ValueError("entry and anchor ids must be unique")
        entry_ids = {e.id for e in self.entries}
        for anchor in self.anchors:
            if anchor.context not in self.contexts:
                raise ValueError(f"anchor {anchor.id}: unknown context {anchor.context}")
            if not 0 <= anchor.sentence < len(self.sentences):
                raise ValueError(f"anchor {anchor.id}: no sentence {anchor.sentence}")
            if anchor.entry is not None and anchor.entry not in entry_ids:
                raise ValueError(f"anchor {anchor.id}: unknown entry {anchor.entry}")
        return self


@dataclass(frozen=True)
class Trial:
    clip_id: str
    wav_path: str  # relative to the blind output directory


@dataclass(frozen=True)
class TrialKey:
    entry_id: str
    sentence_idx: int
    context: str
    is_anchor: bool


def load_manifest(path: Path) -> Manifest:
    return Manifest.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def build_trials(manifest: Manifest, seed: int) -> tuple[list[Trial], dict[str, TrialKey]]:
    """One block per voice, so "same person" can be rated. Blocks and clips are shuffled.

    The block letter in a clip id says only that clips share a voice, not which entry it is.
    """
    rng = random.Random(seed)
    blocks = {
        entry.id: [
            TrialKey(entry.id, sentence, context, False)
            for sentence in range(len(manifest.sentences))
            for context in manifest.contexts
        ]
        for entry in manifest.entries
    }
    for anchor in manifest.anchors:
        block = anchor.entry or rng.choice([e.id for e in manifest.entries])
        blocks[block].append(TrialKey(anchor.id, anchor.sentence, anchor.context, True))

    order = list(blocks.values())
    rng.shuffle(order)
    trials, key = [], {}
    for letter, block in zip(string.ascii_uppercase, order, strict=False):
        rng.shuffle(block)
        for number, trial_key in enumerate(block, 1):
            clip_id = f"{letter}{number:02d}"
            trials.append(Trial(clip_id, f"{clip_id}.wav"))
            key[clip_id] = trial_key
    return trials, key
