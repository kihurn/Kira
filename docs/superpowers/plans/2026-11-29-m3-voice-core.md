# M3: Voice-Core (Pure Turn-Taking Logic) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the turn-taking brain (floor controller, draft registry, context trimmer, backchannel classifier) as pure, deterministic Python with no audio, GPU or Pipecat dependency.

**Architecture:** An event-in, actions-out state machine. The pipeline (M4) translates VAD, Smart Turn, STT and playback signals into `Event`s, calls `FloorController.handle(event)`, and executes the returned `Action`s. Time arrives inside events, so tests are fully deterministic.

**Tech Stack:** Python 3.11, stdlib dataclasses, pytest. No third-party runtime deps.

**Spec:** `docs/superpowers/specs/2026-11-28-voice-assistant-design.md` sections 6.3, 6.4 and 6.6. Also read `docs/superpowers/plans/2026-11-29-00-module-index.md`.

## Global Constraints
- Package `va-voice` at `voice/`, import root `va_voice`. This module only touches `voice/src/va_voice/core/` and `voice/tests/core/`.
- No imports of `time`, `asyncio`, `pipecat` or any audio library in `va_voice.core`.
- Defaults (spec 6.3, 12):
  - `duck_window_s = 0.3`
  - `resume_timeout_s = 0.8`
  - `backchannel_max_words = 3`
  - `cues_enabled = frozenset()` (all cues OFF by default)
- Speculative work never has side effects. Only committed revisions may (spec 6.4).
- There is no "I don't understand" behaviour anywhere (spec 2, anti-goals).

## Review Focus
- **A transcript revision that arrives late,** after a newer one, must not overwrite the newer text. The controller keeps the highest `rev_id`. Test in Task 4.
- **The user starts speaking during the overlap and keeps talking** (an interruption that becomes a long turn). After `CancelReply`, the overlap text is the start of the new user turn and is not lost. Test in Task 5.
- **`ReplyFinished` arrives while ducked.** It must not leave the controller stuck in `ASSISTANT_DUCKED`. Test in Task 5.
- **Empty or whitespace-only transcript when Smart Turn says done.** It commits nothing, and no `CommitTurn` with empty text. Test in Task 4.
- **Punctuation and case in backchannels** ("Yeah.", "Mm-hm!", "uh huh") all classify as backchannel. Test in Task 1.

---

### Task 1: Package, event/action types, backchannel classifier

**Files:**
- Create: `voice/pyproject.toml` (name `va-voice`, py 3.11, deps: `va-contracts` workspace). Add `voice` to the root workspace members.
- Create: `voice/src/va_voice/__init__.py`, `voice/src/va_voice/core/__init__.py`
- Create: `voice/src/va_voice/core/events.py`, `voice/src/va_voice/core/backchannel.py`
- Test: `voice/tests/core/test_backchannel.py`

**Interfaces:**
- Produces in `events.py` (all `@dataclass(frozen=True)`, each event has `t: float`):
  - **Events:**
    - `VadStart(t)`, `VadStop(t)`
    - `SmartTurn(t, done: bool)`
    - `Transcript(t, rev_id: int, text: str)`
    - `UserNonSpeech(t, kind: Literal["laugh", "cough"])`
    - `ReplyStarted(t, reply_id: int, n_phrases: int, ends_with_question: bool)`
    - `PhrasePlayed(t, reply_id: int, phrase_index: int)`
    - `ReplyFinished(t, reply_id: int)`
    - `Tick(t)`
    - `Event = Union[...]` of all of the above
  - **Actions:**
    - `Duck()`, `Unduck()`
    - `CancelReply(reply_id: int)`
    - `CommitTurn(rev_id: int, text: str)`
    - `StartDraft(rev_id: int, text: str)`
    - `DiscardDraftsOlderThan(rev_id: int)`
    - `PlayCue(category: str)`
    - `Action = Union[...]`
  - `State(Enum)`: `LISTENING`, `USER_SPEAKING`, `USER_PAUSED`, `ASSISTANT_SPEAKING`, `ASSISTANT_DUCKED`
- Produces in `backchannel.py`:
  - `BACKCHANNEL_WORDS: frozenset[str]` = {yeah, yep, yes, ya, mhm, mm, mmhm, hmm, uh, huh, uhhuh, right, okay, ok, sure, cool, nice, ah, oh, aha}
  - `normalize(text: str) -> list[str]`: lowercase, hyphens removed inside words ("mm-hm" → "mmhm"), other punctuation stripped, split on whitespace
  - `is_backchannel(text: str, max_words: int = 3) -> bool`: true when 1..max_words tokens and every token is in `BACKCHANNEL_WORDS`

- [ ] **Step 1: Write the failing tests**

```python
import pytest
from va_voice.core.backchannel import is_backchannel

@pytest.mark.parametrize("t", ["yeah", "Yeah.", "Mm-hm!", "uh huh", "right, right", "okay", "oh"])
def test_backchannels(t):
    assert is_backchannel(t)

@pytest.mark.parametrize("t", ["", "  ", "wait", "yeah but", "no", "wait I meant Friday",
                               "yeah yeah yeah yeah"])
def test_not_backchannels(t):
    assert not is_backchannel(t)
```

- [ ] **Step 2: Run them.** Command: `uv run pytest voice/tests/core/test_backchannel.py -v`. Expected: FAIL (import).
- [ ] **Step 3: Implement** `events.py` and `backchannel.py` per the Interfaces.
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit.** `git add -A && git commit -m "voice-core: events and backchannel classifier"`

### Task 2: Context trimmer

**Files:**
- Create: `voice/src/va_voice/core/trim.py`
- Test: `voice/tests/core/test_trim.py`

**Interfaces:**
- Produces: `trim_assistant_turn(phrases: list[str], fully_played: int, partial_played: bool) -> tuple[str, bool]`
  - Returns `(heard_text, interrupted)`.
  - `heard_text` is the first `fully_played` phrases joined by a single space. If `partial_played`, it also includes the next phrase followed by `" [interrupted]"`.
  - `interrupted` is `True` when `fully_played < len(phrases)`.

- [ ] **Step 1: Write the failing tests**

```python
from va_voice.core.trim import trim_assistant_turn

P = ["It's on Thursday.", "The venue opens at eight.", "Bring a jacket."]

def test_fully_heard():
    assert trim_assistant_turn(P, 3, False) == (" ".join(P), False)

def test_cut_between_phrases():
    assert trim_assistant_turn(P, 1, False) == ("It's on Thursday.", True)

def test_cut_mid_phrase():
    assert trim_assistant_turn(P, 1, True) == (
        "It's on Thursday. The venue opens at eight. [interrupted]", True)

def test_cut_before_anything():
    assert trim_assistant_turn(P, 0, True) == ("It's on Thursday. [interrupted]", True)
    assert trim_assistant_turn(P, 0, False) == ("", True)
```

- [ ] **Step 2: Run them.** Command: `uv run pytest voice/tests/core/test_trim.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `trim_assistant_turn`.
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "voice-core: context trimmer"`

### Task 3: Draft registry (speculation bookkeeping)

**Files:**
- Create: `voice/src/va_voice/core/drafts.py`
- Test: `voice/tests/core/test_drafts.py`

**Interfaces:**
- Produces: `class DraftRegistry(Generic[H])`, where `H` is any handle type the pipeline chooses (e.g. an asyncio Task):
  - `register(rev_id: int, handle: H) -> None`
  - `invalidate_older_than(rev_id: int) -> list[H]`: removes and returns handles with `rev_id <` the given one
  - `accept_result(rev_id: int) -> bool`: true only if `rev_id` is still registered (late results from stale revisions are rejected)
  - `commit(rev_id: int) -> H | None`: marks it committed and invalidates all others
  - `allow_side_effects(rev_id: int) -> bool`: true only for the committed `rev_id`
  - `clear() -> list[H]`

- [ ] **Step 1: Write the failing tests**

```python
from va_voice.core.drafts import DraftRegistry

def test_stale_result_rejected():
    r = DraftRegistry[str]()
    r.register(1, "d1"); r.register(2, "d2")
    assert r.invalidate_older_than(2) == ["d1"]
    assert r.accept_result(1) is False and r.accept_result(2) is True

def test_side_effects_only_after_commit():
    r = DraftRegistry[str]()
    r.register(5, "d5")
    assert r.allow_side_effects(5) is False
    assert r.commit(5) == "d5"
    assert r.allow_side_effects(5) is True and r.allow_side_effects(4) is False

def test_commit_unknown_returns_none():
    assert DraftRegistry[str]().commit(9) is None
```

- [ ] **Step 2: Run them.** Command: `uv run pytest voice/tests/core/test_drafts.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `DraftRegistry` (dict of `rev_id` → handle, plus `committed: int | None`).
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "voice-core: draft registry"`

### Task 4: Floor controller, user-turn flow

**Files:**
- Create: `voice/src/va_voice/core/floor.py`
- Test: `voice/tests/core/test_floor_user_turn.py`

**Interfaces:**
- Consumes: events and actions from Task 1.
- Produces:
  - `@dataclass(frozen=True) class FloorConfig(duck_window_s: float = 0.3, resume_timeout_s: float = 0.8, backchannel_max_words: int = 3, cues_enabled: frozenset[str] = frozenset())`
  - `class FloorController`:
    - `__init__(self, config: FloorConfig = FloorConfig())`
    - `handle(self, event: Event) -> list[Action]`
    - property `state: State`
    - property `latest_text: str`

**Transitions in this task (no assistant speech yet):**

| State | Event | Result |
|---|---|---|
| `LISTENING` or `USER_PAUSED` | `VadStart` | → `USER_SPEAKING` |
| any | `Transcript` | If `rev_id` > the stored one, store it and its text, and emit `DiscardDraftsOlderThan(rev_id)` if a draft was started for an older revision. Lower `rev_id`s are ignored. |
| `USER_SPEAKING` | `VadStop` | → `USER_PAUSED`. Emit `StartDraft(rev, text)` if the text is non-blank. |
| `USER_PAUSED` | `SmartTurn(done=True)` | If the text is non-blank, emit `CommitTurn(rev, text)` and reset the stored text. → `LISTENING` |
| `USER_PAUSED` | `SmartTurn(done=False)` | Stay. Emit `PlayCue("backchannel")` only if `"backchannel"` is in `cues_enabled`. |

- [ ] **Step 1: Write the failing tests**

```python
from va_voice.core.events import *
from va_voice.core.floor import FloorController, FloorConfig

def run(fc, events):
    out = []
    for e in events:
        out += fc.handle(e)
    return out

def test_thinking_pause_stays_silent():
    fc = FloorController()
    acts = run(fc, [VadStart(0), Transcript(0.5, 1, "so I was thinking"), VadStop(1.0),
                    SmartTurn(1.1, done=False)])
    assert acts == [StartDraft(1, "so I was thinking")]
    assert fc.state == State.USER_PAUSED

def test_cue_only_when_enabled():
    fc = FloorController(FloorConfig(cues_enabled=frozenset({"backchannel"})))
    acts = run(fc, [VadStart(0), Transcript(0.5, 1, "so"), VadStop(1), SmartTurn(1.1, done=False)])
    assert PlayCue("backchannel") in acts

def test_done_commits_latest_revision_and_discards_old_draft():
    fc = FloorController()
    acts = run(fc, [VadStart(0), Transcript(0.4, 1, "Thursday"), VadStop(0.6),
                    VadStart(0.9), Transcript(1.2, 2, "Thursday, actually Friday"), VadStop(1.5),
                    SmartTurn(1.6, done=True)])
    assert DiscardDraftsOlderThan(2) in acts
    assert acts[-1] == CommitTurn(2, "Thursday, actually Friday")
    assert fc.state == State.LISTENING

def test_late_older_revision_ignored():
    fc = FloorController()
    run(fc, [VadStart(0), Transcript(0.5, 2, "newer"), Transcript(0.6, 1, "older")])
    assert fc.latest_text == "newer"

def test_blank_transcript_never_commits():
    fc = FloorController()
    acts = run(fc, [VadStart(0), Transcript(0.3, 1, "  "), VadStop(0.5), SmartTurn(0.6, done=True)])
    assert not any(isinstance(a, (CommitTurn, StartDraft)) for a in acts)
```

- [ ] **Step 2: Run them.** Command: `uv run pytest voice/tests/core/test_floor_user_turn.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the transitions in `floor.py`. Track `_rev`, `_text` and `_draft_rev: int | None`.
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "voice-core: floor controller user-turn flow"`

### Task 5: Floor controller, barge-in

**Files:**
- Modify: `voice/src/va_voice/core/floor.py`
- Test: `voice/tests/core/test_floor_barge_in.py`

**Transitions added:**

| State | Event | Result |
|---|---|---|
| any | `ReplyStarted` | → `ASSISTANT_SPEAKING`. Store `reply_id`, `n_phrases`, `ends_with_question`, and set `played = 0`. |
| any | `PhrasePlayed` | `played = phrase_index + 1` |
| `ASSISTANT_SPEAKING` | `VadStart(t)` | Emit `Duck()`. → `ASSISTANT_DUCKED`. Record `onset = t` and `overlap_rev_floor = current rev` (overlap text = revisions after onset). |
| `ASSISTANT_DUCKED` | `Transcript` or `Tick` with `t - onset >= duck_window_s` | Classify the overlap (see below). |
| `ASSISTANT_DUCKED` | `UserNonSpeech` | Emit `Unduck()`. → `ASSISTANT_SPEAKING` |
| `ASSISTANT_DUCKED` | `ReplyFinished` | → `USER_SPEAKING`. Keep the overlap text as the start of the user's turn. Emit `Unduck()`. |
| `ASSISTANT_SPEAKING` | `ReplyFinished` | → `LISTENING` |

**Classifying the overlap:**
- `answer_position` = `ends_with_question and played >= n_phrases - 1`.
- If the overlap text is a backchannel **and not** `answer_position`: emit `Unduck()`, → `ASSISTANT_SPEAKING`, and keep the overlap **under review** (spec 13). While under review, each newer `Transcript` re-classifies the overlap text: if it is no longer a backchannel and is non-blank ("yeah, but no"), emit `CancelReply(reply_id)` and → `USER_SPEAKING` with the full overlap text as the user's text. On `VadStop`, review ends and the overlap text is discarded (never committed).
- Else, if the overlap text is non-blank: emit `CancelReply(reply_id)`, → `USER_SPEAKING`. The overlap text becomes the current user text, so the normal user-turn flow continues.
- Else (blank), if `t - onset >= resume_timeout_s`: emit `Unduck()`, → `ASSISTANT_SPEAKING`.

- [ ] **Step 1: Write the failing tests**

```python
from va_voice.core.events import *
from va_voice.core.floor import FloorController

def speaking(fc, n=3, q=False):
    fc.handle(ReplyStarted(10.0, reply_id=7, n_phrases=n, ends_with_question=q))

def test_yeah_mid_reply_resumes():
    fc = FloorController(); speaking(fc)
    acts = fc.handle(VadStart(11.0)) + fc.handle(Transcript(11.35, 1, "yeah"))
    assert acts == [Duck(), Unduck()] and fc.state == State.ASSISTANT_SPEAKING
    acts = fc.handle(Tick(12.0))
    assert not any(isinstance(a, CommitTurn) for a in acts)

def test_wait_cancels_and_becomes_user_turn():
    fc = FloorController(); speaking(fc)
    fc.handle(PhrasePlayed(10.5, 7, 0))
    acts = fc.handle(VadStart(11.0)) + fc.handle(Transcript(11.4, 1, "wait I meant Friday"))
    assert acts == [Duck(), CancelReply(7)] and fc.state == State.USER_SPEAKING
    acts = fc.handle(VadStop(11.8)) + fc.handle(SmartTurn(11.9, done=True))
    assert CommitTurn(1, "wait I meant Friday") in acts

def test_yeah_after_question_is_an_answer():
    fc = FloorController(); speaking(fc, n=2, q=True)
    fc.handle(PhrasePlayed(10.5, 7, 0))
    acts = fc.handle(VadStart(11.0)) + fc.handle(Transcript(11.4, 1, "yeah"))
    assert CancelReply(7) in acts

def test_cough_resumes():
    fc = FloorController(); speaking(fc)
    acts = fc.handle(VadStart(11.0)) + fc.handle(UserNonSpeech(11.1, "cough"))
    assert acts == [Duck(), Unduck()]

def test_no_words_times_out_to_resume():
    fc = FloorController(); speaking(fc)
    fc.handle(VadStart(11.0))
    assert fc.handle(Tick(11.5)) == []
    assert fc.handle(Tick(11.85)) == [Unduck()]

def test_backchannel_that_turns_substantive_cancels_later():
    fc = FloorController(); speaking(fc)
    acts = fc.handle(VadStart(11.0)) + fc.handle(Transcript(11.35, 1, "yeah"))
    assert acts == [Duck(), Unduck()]
    acts = fc.handle(Transcript(11.9, 2, "yeah but no, Friday"))
    assert acts == [CancelReply(7)] and fc.state == State.USER_SPEAKING
    assert fc.latest_text == "yeah but no, Friday"

def test_backchannel_review_ends_on_vad_stop():
    fc = FloorController(); speaking(fc)
    fc.handle(VadStart(11.0)); fc.handle(Transcript(11.35, 1, "yeah"))
    assert fc.handle(VadStop(11.6)) == [] and fc.state == State.ASSISTANT_SPEAKING
    assert fc.handle(Transcript(11.7, 2, "yeah")) == []

def test_reply_finished_while_ducked_not_stuck():
    fc = FloorController(); speaking(fc)
    fc.handle(VadStart(11.0))
    acts = fc.handle(ReplyFinished(11.1, 7))
    assert Unduck() in acts and fc.state == State.USER_SPEAKING
```

- [ ] **Step 2: Run them.** Command: `uv run pytest voice/tests/core/test_floor_barge_in.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the transitions above in `floor.py`.
- [ ] **Step 4: Run them.** Command: `uv run pytest voice/tests/core -v`. Expected: all PASS, including Task 4 tests.
- [ ] **Step 5: Commit.** `git commit -m "voice-core: barge-in duck/resume/cancel"`

### Task 6: Acceptance scenarios as scripted event streams

**Files:**
- Create: `voice/tests/core/test_acceptance_scenarios.py`

**Interfaces:**
- Consumes: `FloorController` and `trim_assistant_turn`.

This encodes the spec's replay acceptance test (section 9) at the logic level, so M4 can't regress it.

- [ ] **Step 1: Write the test.** One test runs one continuous event stream:
  1. The assistant reply `reply_id=1` with 4 phrases. A quiet "yeah" at phrase 1 → assert `Duck` then `Unduck`, and no `CancelReply`.
  2. `PhrasePlayed` for phrases 1 and 2, then "wait — I meant Friday" mid-phrase 3 → assert `CancelReply(1)`. Then `trim_assistant_turn(phrases, fully_played=2, partial_played=True)` returns text ending in `" [interrupted]"` that does not contain phrase 4.
  3. The user's next utterance with `VadStop` + `SmartTurn(done=False)` → assert no `CommitTurn`, and state `USER_PAUSED`.
- [ ] **Step 2: Run it.** Command: `uv run pytest voice/tests/core/test_acceptance_scenarios.py -v`. Expected: PASS (if it fails, fix `floor.py`, not the test).
- [ ] **Step 3: Lint.** Command: `uv run ruff check voice`. Expected: clean.
- [ ] **Step 4: Commit.** `git commit -m "voice-core: acceptance scenarios"`
