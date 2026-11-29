# M0: Contracts + Repo Skeleton Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create the uv workspace and the shared `va_contracts` package of pydantic models used by every other module.

**Architecture:** A single Python package, `contracts/` (import name `va_contracts`), holds the hub API models, session and turn records, and the metrics record. Both the desktop and the laptop install it, so the two sides can't drift apart.

**Tech Stack:** Python 3.11, uv workspace, pydantic v2, pytest, ruff.

**Spec:** `docs/superpowers/specs/2026-11-28-voice-assistant-design.md` (sections 6.9, 7.1, 7.5, 8). Also read `docs/superpowers/plans/2026-11-29-00-module-index.md`.

## Global Constraints
- Python 3.11. pydantic >= 2.6.
- The package has no runtime dependencies other than pydantic.
- `NoteType` values are exactly `person`, `place`, `preference`, `event`, `session`, `profile` (spec 7.1).
- All endpoints are versioned under `/v1`. Auth is the header `Authorization: Bearer <token>` (spec 12).

## Review Focus
- Non-ASCII names ("Jalan Jasmin", Mandarin place names) must round-trip through JSON unchanged. Covered by a test in Task 2.
- A `MemoryOp` with `op="replace"` but no `old_fact` must be rejected at validation. Covered in Task 2.
- A `note_path` containing `..` or starting with `/` must be rejected, to prevent path traversal into the laptop filesystem. Covered in Task 2.
- A `TurnRecord` has `heard_text` only for assistant turns; for user turns it must be `None`. Covered in Task 3.
- `TurnMetrics` fields may be missing for a turn that never produced audio (e.g. `<wait>`). Those fields must be optional, not 0. Covered in Task 3.

---

### Task 1: Workspace skeleton

**Files:**
- Create: `pyproject.toml` (workspace root)
- Create: `contracts/pyproject.toml`
- Create: `contracts/src/va_contracts/__init__.py`
- Create: `.gitignore`, `README.md`
- Create: `contracts/tests/test_import.py`

**Interfaces:**
- Produces: an installable package `va_contracts` and a uv workspace that other modules join by adding themselves to `[tool.uv.workspace] members`.

- [ ] **Step 1: Write the failing test** `contracts/tests/test_import.py`

```python
def test_package_imports():
    import va_contracts
    assert va_contracts.__version__ == "0.1.0"
```

- [ ] **Step 2: Run it.** Command: `uv run pytest contracts -v`. Expected: FAIL (no package).
- [ ] **Step 3: Create the files.**
  - Root `pyproject.toml`: `[tool.uv.workspace] members = ["contracts"]`, plus ruff config (line-length 100, target py311).
  - `contracts/pyproject.toml`: name `va-contracts`, `requires-python = ">=3.11,<3.12"`, dependency `pydantic>=2.6`, hatchling build with src layout.
  - `__init__.py`: `__version__ = "0.1.0"`.
  - `.gitignore`: Python defaults plus `sessions/`, `*.wav`, `*.sqlite`, `.env`, `models/`.
- [ ] **Step 4: Run it.** Command: `uv run pytest contracts -v`. Expected: PASS.
- [ ] **Step 5: Commit.** `git add -A && git commit -m "contracts: workspace skeleton"`

### Task 2: Hub API models

**Files:**
- Create: `contracts/src/va_contracts/hub.py`
- Test: `contracts/tests/test_hub.py`

**Interfaces:**
- Produces (all pydantic `BaseModel`):
  - `NoteType(str, Enum)`: `person`, `place`, `preference`, `event`, `session`, `profile`
  - `SearchRequest(query: str (min_length 1), k: int = 5 (1..50), types: list[NoteType] | None = None, expand_links: bool = False)`
  - `SearchHit(note_path: str, heading: str, text: str, score: float, frontmatter: dict[str, Any], via_link: bool = False)`
  - `SearchResponse(hits: list[SearchHit], took_ms: float)`
  - `MemoryOp(op: Literal["upsert", "delete", "replace"], type: NoteType, entity: str (min_length 1), fact: str, old_fact: str | None = None, source: str)`. Validator: `replace` and `delete` require `old_fact`.
  - `WriteMemoryRequest(ops: list[MemoryOp])`, `WriteMemoryResponse(applied: int, deferred: list[str], skipped: list[str])`
  - `LexiconEntry(term: str, respelling: str | None = None, stt_hint: bool = True)`, `LexiconResponse(entries: list[LexiconEntry])`
  - `ProfileResponse(markdown: str, updated_at: datetime)`
  - `NoteResponse(note_path: str, frontmatter: dict[str, Any], body: str)`
  - `HealthResponse(status: Literal["ok", "degraded"], notes_indexed: int, embed_model: str)`
  - `validate_note_path(p: str) -> str`: rejects absolute paths, `..` segments and backslashes. Used as a field validator on `SearchHit.note_path` and `NoteResponse.note_path`.
  - Module constants: `API_PREFIX = "/v1"` and `ENDPOINTS = {"search": "POST /v1/search", "note": "GET /v1/notes/{note_path}", "profile": "GET /v1/profile", "lexicon_get": "GET /v1/lexicon", "lexicon_add": "POST /v1/lexicon", "memory": "POST /v1/memory", "session": "POST /v1/sessions", "health": "GET /v1/health"}`

- [ ] **Step 1: Write the failing tests**

```python
import pytest
from pydantic import ValidationError
from va_contracts.hub import (MemoryOp, NoteType, SearchHit, SearchRequest, validate_note_path)

def test_search_request_defaults():
    r = SearchRequest(query="mom trip")
    assert r.k == 5 and r.types is None and r.expand_links is False

def test_search_request_rejects_empty_query():
    with pytest.raises(ValidationError):
        SearchRequest(query="")

def test_replace_requires_old_fact():
    with pytest.raises(ValidationError):
        MemoryOp(op="replace", type=NoteType.event, entity="Mom trip", fact="9 days", source="s1")

def test_non_ascii_round_trip():
    hit = SearchHit(note_path="Assistant/Memory/Places/Jalan Jasmin.md", heading="成都",
                    text="Jalan Jasmin, Cheras", score=0.5, frontmatter={"places": ["Jalan Jasmin"]})
    assert SearchHit.model_validate_json(hit.model_dump_json()) == hit

@pytest.mark.parametrize("bad", ["/etc/passwd", "../x.md", "a/../../b.md", "a\\b.md"])
def test_note_path_traversal_rejected(bad):
    with pytest.raises(ValueError):
        validate_note_path(bad)
```

- [ ] **Step 2: Run them.** Command: `uv run pytest contracts/tests/test_hub.py -v`. Expected: FAIL (import error).
- [ ] **Step 3: Implement** the models above in `hub.py`.
- [ ] **Step 4: Run them.** Same command. Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -am "contracts: hub API models"` (add new files first).

### Task 3: Session, turn and metrics records

**Files:**
- Create: `contracts/src/va_contracts/session.py`, `contracts/src/va_contracts/metrics.py`
- Test: `contracts/tests/test_session_metrics.py`

**Interfaces:**
- Produces:
  - `TurnRecord(turn_id: int, role: Literal["user", "assistant"], text: str, heard_text: str | None = None, interrupted: bool = False, mood: str | None = None, t_start: float, t_end: float)`. Validator: `heard_text` must be `None` when `role == "user"`.
  - `SessionIngest(session_id: str, started_at: datetime, ended_at: datetime, turns: list[TurnRecord], summary: str, facts: list[MemoryOp], new_terms: list[LexiconEntry] = [])`
  - `SessionIngestResponse(session_note_path: str, facts_applied: int, facts_deferred: int)`
  - `TurnMetrics(session_id: str, turn_id: int, user_speech_end: float, turn_committed: float | None = None, first_llm_token: float | None = None, first_audible: float | None = None, first_useful_words: float | None = None, barge_in_onset: float | None = None, barge_in_ducked: float | None = None, barge_in_silent: float | None = None, playback_underruns: int = 0, peak_vram_mib: int | None = None, outcome: Literal["reply", "wait", "cancelled", "backchannel_resumed"])`
  - `TurnMetrics.latency_first_audible() -> float | None`, which returns `first_audible - user_speech_end`, or `None`.

- [ ] **Step 1: Write the failing tests**

```python
import pytest
from va_contracts.session import TurnRecord
from va_contracts.metrics import TurnMetrics

def test_user_turn_cannot_have_heard_text():
    with pytest.raises(ValueError):
        TurnRecord(turn_id=1, role="user", text="hi", heard_text="hi", t_start=0, t_end=1)

def test_wait_turn_metrics_optional():
    m = TurnMetrics(session_id="s", turn_id=1, user_speech_end=10.0, outcome="wait")
    assert m.first_audible is None and m.latency_first_audible() is None

def test_latency_first_audible():
    m = TurnMetrics(session_id="s", turn_id=1, user_speech_end=10.0, first_audible=10.85, outcome="reply")
    assert m.latency_first_audible() == pytest.approx(0.85)
```

- [ ] **Step 2: Run them.** Command: `uv run pytest contracts -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the models in `session.py` and `metrics.py`.
- [ ] **Step 4: Run them.** Expected: PASS. Then `uv run ruff check contracts`, which should be clean.
- [ ] **Step 5: Commit.** `git commit -m "contracts: session and metrics records"`
