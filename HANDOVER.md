# Handover: Self-Hosted Expressive Voice Assistant

Date: 2026-11-29. The design is approved. Plans for M0–M3 are written. **No code has been written yet.**

## What the user wants
A self-hosted voice assistant that feels like ChatGPT voice mode. In priority order:
1. **(b)** a believably human voice and timing
2. **(a)** useful, with memory of the user via an Obsidian vault
3. **(c)** true native full-duplex (deferred)

The user is in Malaysia and speaks English with Malay place names mixed in (e.g. "Jalan Jasmin", "Cheras", "Subang"). They want the assistant's voice to be **US English, female, calm**.

## Hardware
- **Desktop (all real-time work):** Windows, Ryzen 5 7500F, RTX 4070 Super 12 GB, 32 GB RAM. On 24/7. Docker and Ollama are installed.
  - After a reboot: **10,505 MiB VRAM free**.
  - The user's existing `gemma4-12b-otto` setup uses ~7.8 GB at ~100 tok/s (MTP speculative decoding, Q8 KV cache, flash attention). It does **not** fit alongside STT and TTS, so we start with an ~8B model using the same tricks.
  - Rule: **if it doesn't fit, cut LLM size first.**
- **Laptop (24/7 knowledge hub):** Linux Mint, i5-1135G7, 16 GB, no usable GPU. Connected over gigabit LAN.
- **Testing setup:** headset mic plus headphones. NVIDIA Broadcast off. Phone client comes later.

## Key decisions (all recorded in the spec)
- **Framework:** Pipecat modular pipeline ("modular full-duplex"). Rejected: Moshi (deferred), LiveKit (fallback for phone later), hand-rolled loop, Rust rewrite (the hot path is already C++/CUDA).
- **Floor controller:** a pure-logic state machine.
  - Silence is the default.
  - Ducking happens on the client, then it decides: a backchannel ("yeah") resumes playback, unless the assistant just asked a question. A real interruption ("wait…") cancels.
  - Context is trimmed to what was actually heard, with partly heard phrases marked `[interrupted]`.
  - Never "sorry, I don't get that"; the LLM can output `<wait>`.
- **Speculation:** transcript revision IDs. Stale drafts and searches are discarded. Only committed turns may have side effects.
- **GPU:** playback-buffer-low gives TTS priority.
- **Expressiveness:**
  - TTS bake-off: Chatterbox Turbo first, Kokoro as baseline, plus Dia2, Qwen3-TTS and others.
  - Zero-shot voice cloning from a 10–15 s clip.
  - **Expresso dataset:** per-mood reference clips from one speaker, real recorded nonverbals for the sound library, and human anchors in the blind test. Fine-tuning only if needed later.
  - **All cues are behind flags and OFF by default.** Each one is enabled only after a listening test.
- **Bridging line:** while a tool runs, the assistant speaks an on-topic line; never dead air.
- **Vault-hub (laptop):**
  - SQLite with FTS5 + sqlite-vec, hybrid search with reciprocal rank fusion, link expansion, p95 < 50 ms.
  - A **single write API**: agents never write vault files directly.
  - Auto-applied memory with a `Changelog.md`.
  - REST plus MCP (streamable HTTP), bearer token, LAN only.
  - Sessions are summarized on the desktop GPU, then stored on the laptop.
- **External tools** (web, maps, Foodpanda) come later.

## Reviewed and advised against
- The user's "gpu-unlock" pre-boot partition (Secure Boot disabled, claimed tensor-core unlock). It's unverified, the numbers don't show a doubling, and it's a bootkit risk. The advice was to remove it and re-enable Secure Boot.
- The memory overclock of +1000 MHz. Benchmark it against +500; unstable GDDR6X silently slows down rather than crashing.

## Files
- `docs/superpowers/specs/2026-11-28-voice-assistant-design.md`: the approved design (section 12 has the post-review decisions)
- `docs/superpowers/plans/2026-11-29-00-module-index.md`: the module map, build order, agent rules and interfaces. **Read first.**
- `docs/superpowers/plans/2026-11-29-m0-contracts.md`: M0, uv workspace and the `va_contracts` pydantic models
- `docs/superpowers/plans/2026-11-29-m1-bakeoff.md`: M1, VRAM/TTS/STT bake-off and the blind test (two human checkpoints)
- `docs/superpowers/plans/2026-11-29-m2-vault-hub.md`: M2, the laptop hub
- `docs/superpowers/plans/2026-11-29-m3-voice-core.md`: M3, the floor controller, draft registry and context trimmer
- M4–M8 plans are **deliberately not written yet.** Write each one after its dependencies are merged, against the installed Pipecat version and the M1 bake-off report.

## Agent allocation (user has Opus, Sonnet, Sol, Astra)
- **Opus:** lead. Writes the M4–M8 plans, does the final review per module, approves contract changes.
- **Sonnet:** builder A. M0 → M3 → M1, later M4 and M6.
- **Sol:** builder B. M2, later M7 and M5.
- **Astra:** research and listening critique. No coding.
- A fresh chat per module. Each gets only the index, the spec and its plan. Builders cross-review each other's diffs.
- The "caveman" skill is OK for builders only. Skip "graphify" for now. "ponytail" is unknown; read any skill before installing it.

## Next steps
1. Put the repo on GitHub or the user's machine. It was created in an ephemeral cloud container.
2. Sonnet implements M0.
3. In parallel: M3 (Sonnet) and M2 (Sol).
4. M1, plus the user's listening and recording sittings. This produces `bakeoff/report.md`.
5. Opus writes the M4 plan from the report and the merged M3.

## Open items from the user
- Pick a calm female Expresso speaker (or LibriTTS-R as plan B). Collect 3–5 reference clips plus Expresso anchor clips.
- Edit the Malaysian names list in `bakeoff/stt_sentences.yaml` once M1 creates it.
- Decide where to edit Obsidian. Syncthing from the desktop to the laptop is assumed.
