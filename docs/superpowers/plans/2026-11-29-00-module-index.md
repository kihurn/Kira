# Module Index: Self-Hosted Expressive Voice Assistant

**Spec:** `docs/superpowers/specs/2026-11-28-voice-assistant-design.md`. Every agent reads the spec sections listed for its module, plus this index, plus its own plan. Nothing else is required.

> **Updated 2026-11-29 (spec section 13):**
> - M2 is built by the V4ULT project (see `docs/handoffs/v4ult-hub.md`). `va_contracts.hub` stays here, in M0, as the contract it must pass.
> - Build order is M0, then M1 first, with M2 and M3 in parallel.
> - The M3 overlap rule changes: a backchannel stays under review until the user's speech ends.
> - The TTS gates are relaxed: TTFA up to ~500 ms, and naturalness outranks speed.
>
> Plans written before this note must be revised to match before they are built.

## Why modules

The project is too large for one agent context. Each module:
- lives in **its own top-level folder** and only touches files there (plus tests)
- talks to other modules **only through declared interfaces**: `contracts/`, or the Python signatures listed in this index
- has its own plan file and its own acceptance criteria
- can be reviewed and merged on its own

**Rule for agents:** if your task seems to need a change outside your module folder, or a change to `contracts/`, **stop and report it**. Don't make the change. Contract changes are their own task.

## Module map

| ID | Module | Folder | Runs on | Depends on | Spec sections | Plan |
|---|---|---|---|---|---|---|
| M0 | Contracts + repo skeleton | `contracts/`, root | both | — | 7.5, 8 | `2026-11-29-m0-contracts.md` |
| M1 | Bake-off (TTS/STT/VRAM) | `bakeoff/` | desktop | M0 skeleton | 3, 6.7, 9 (Phase 0), 12 | `2026-11-29-m1-bakeoff.md` |
| M2 | Vault-hub | `vault-hub/` | laptop | M0 | 7, 12 | `2026-11-29-m2-vault-hub.md` |
| M3 | Voice-core (pure logic) | `voice/src/va_voice/core/` | desktop | M0 | 6.3, 6.4, 6.6 | `2026-11-29-m3-voice-core.md` |
| M4 | Voice pipeline (Pipecat + client + metrics + recorder) | `voice/src/va_voice/pipeline/`, `voice/client/` | desktop | M1 results, M3 | 6.1, 6.2, 6.5, 6.8, 6.9 | *written after M1 + M3 are merged* |
| M5 | Replay harness + recording tool | `replay/` | desktop | M4 | 6.9, 9, 12 (replay set) | *written after M4* |
| M6 | Speculation + GPU arbiter wiring | `voice/src/va_voice/pipeline/` | desktop | M4, M5 | 6.4, 6.8, 9 (Phase 2) | *written after M5* |
| M7 | Memory integration (vault tool, bridging line, session end) | `voice/src/va_voice/pipeline/`, `voice/src/va_voice/memory/` | desktop | M2, M4 | 6.5 (tools), 6.10 | *written after M2 + M4* |
| M8 | Expressiveness (cue library, lexicon, mood/laughter tagger) | `voice/src/va_voice/expressive/` | desktop | M1, M4, M5 | 6.7, 9 (Phase 4), 12 (Expresso) | *written after M5* |

### Why M4–M8 plans are deferred
They wrap Pipecat and the TTS that wins the M1 bake-off. Writing their exact steps now would mean guessing library APIs and model choices. Each deferred plan is written by reading the **installed** Pipecat version and the merged code of its dependencies. The scope and interfaces below are fixed now.

## Build order and parallelism

```
M0 ──┬──► M1 (desktop, needs user for listening tests) ──┐
     ├──► M2 (laptop)  ───────────────────────────────┐  │
     └──► M3 (pure logic) ────────────────────────┐   │  │
                                                  ▼   │  ▼
                                                  M4 ◄────┘
                                                  ▼   │
                                                  M5  │
                                       ┌──────────┼───┘
                                       ▼          ▼
                                       M6    M7 (needs M2)
                                                  ▼
                                                  M8
```

After M0, the modules M1, M2 and M3 are **independent and can be built in parallel** by separate agents.

## Shared conventions (all modules)

- Python **3.11**, managed with **uv** as a workspace (root `pyproject.toml`; each module is a workspace member).
- Tests use `pytest`. Lint and format use `ruff`. Every task ends with `uv run pytest <module>` green and `uv run ruff check <module>` clean.
- All model names, hosts, ports and thresholds are **config, not code**. Each module has a `config.py` with a pydantic-settings class. Env var prefixes: `VA_HUB_`, `VA_VOICE_`, `VA_BAKEOFF_`.
- Times inside the voice modules are `float` seconds from a monotonic clock that is **injected** (never call `time.monotonic()` inside pure logic).
- Commit after every task with a message of the form `<module>: <what>` (e.g. `vault-hub: add hybrid search`).

## Interfaces fixed now for deferred modules

**M4 consumes from M3:** `FloorController`, `DraftRegistry`, `trim_assistant_turn`, plus the event and action types defined in the M3 plan.

**M4 consumes from M1:** a winning TTS adapter implementing `va_bakeoff.tts.base.TTSAdapter`. M4 wraps it as a Pipecat TTS service.

**M7 consumes from M2:** the REST API in `contracts/` (`va_contracts.hub`), with base URL `VA_VOICE_HUB_URL` and token `VA_VOICE_HUB_TOKEN`.

**M5 acceptance test** (from spec section 9), owned by M5 and gating M4:
1. "yeah" mid-reply → no cancel.
2. "wait — I meant Friday" → cancel; the next reply context contains only the heard text.
3. Mid-thought pause → no commit.

**Metrics record** (written by M4, read by M5 and M6): one JSON line per turn in `sessions/<session_id>/metrics.jsonl`, matching `va_contracts.metrics.TurnMetrics` (defined in M0).
