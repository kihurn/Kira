# Self-Hosted Expressive Voice Assistant — Design

Date: 2026-11-28
Status: Approved; updated 2026-11-29 (section 13 supersedes earlier sections where they conflict)

## 1. Intent

Build a self-hosted, open-source voice assistant whose conversation *feels* human the way ChatGPT's voice mode does: it listens patiently, acknowledges without taking the floor, absorbs interruptions, laughs and breathes in the right places, and never fills a wait with dead air. It also remembers the user across conversations through a knowledge hub on an always-on laptop, which other agents can use too.

The reference experience is a 23-minute ChatGPT voice session the user analysed. **What felt human:** quiet "mhm" while the user stumbled through reading an itinerary, a surprised "Oh!" on being corrected, an instant halt and pivot on interruption, matching the user's wry tone, micro-breaths before long sentences, paraphrasing a question instead of repeating it, chuckling at jokes, and speaking an on-topic bridging line while a search ran. **What felt robotic:** the same "let me take a look" stall 14 times, 5–6 s of silence while waiting on tools, ending almost every turn with an A-or-B question, 60-second list monologues, chipper "podcast host" energy against a relaxed user, and mispronounced local place names.

### Priorities (user-ranked)
1. **(b) Believably human voice and timing.** First.
2. **(a) Useful, with memory of the user.** Second.
3. **(c) True native full-duplex.** Third. Not pursued now.

## 2. Goals, non-goals, anti-goals

**Goals**
- Natural turn-taking: it never treats a thinking pause or filler ("um…") as the end of a turn.
- Barge-in: it ducks quickly when the user starts speaking, keeps talking through a backchannel ("yeah"), and yields on a real correction ("wait, I meant Friday").
- Expressive speech: nonverbal sounds (chuckle, sigh, breath), tone that mirrors the user, and spoken-style wording.
- Low latency: first audible response at about 900 ms or less after the user's end of turn, with first useful words measured separately.
- Cross-session memory: vault retrieval, post-session summaries and an always-loaded profile.
- A knowledge hub reusable by non-voice agents over REST and MCP.

**Non-goals (for now)**
- Native full-duplex models (Moshi) and fine-tuning them.
- External tools (web search, Google Maps, Foodpanda menus). Planned later; the tool and bridging-line mechanism is designed in now.
- A phone app. The phone comes later as a browser client over the same transport.
- Languages other than English. Local and foreign names inside English speech *are* in scope.
- Rewriting frameworks in Rust.

**Anti-goals** (failure even if it technically works)
- Verbal tics: the same filler, laugh, breath or "oh—" recognizable as a pattern.
- Every event turned into a sound. Silence is a valid, often correct response.
- Dead air during waits, or "sorry, I don't get that" on fillers or fragments.
- Text-shaped replies: bullet lists read aloud, or an A/B survey question every turn.
- Speculative work causing side effects: actions or memory writes from a transcript that was later revised.

## 3. Constraints

- **Desktop** (all real-time work): Windows, Ryzen 5 7500F, RTX 4070 Super with 12 GB VRAM, 32 GB RAM. Always on (only the monitor sleeps). Docker (WSL2 backend) and Ollama are already installed.
- **Laptop** (24/7 knowledge hub): Linux Mint, i5-1135G7, 16 GB RAM, 512 GB NVMe. Its MX350 GPU (2 GB) is not used for inference. No BIOS battery charge limit.
- **Network:** gigabit Ethernet (Cat5e). LAN latency is negligible.
- **VRAM is the binding constraint.** Windows takes about 0.5–1 GB for the display. A prior reading showed only **7,138 MiB free** with apps open. The ~10 GB model budget below is a hypothesis to measure first.
- **Audio for testing:** headset microphone and headphones (no echo path). NVIDIA Broadcast is *off* for testing, because it can suppress soft backchannels and breaths.
- **Language:** English, with local place names and some terms from other languages (e.g. "Jalan Jasmin", "Cheras", "Subang").
- **The vault is empty today.** Agents (this one and others) will write notes into it.
- Implementation will be done by an AI coding model (Sonnet or similar). Every task needs an objective, measurable definition of done.

## 4. Approaches considered

| Approach | Trade-off | Decision |
|---|---|---|
| **Pipecat modular pipeline** | Gives transport, VAD, Smart Turn, interruptions and context trimming for free. We add the realism layer. Its built-in turn logic sometimes needs overriding. | **Chosen** |
| LiveKit Agents | Stronger for mobile and WebRTC at scale, but needs a LiveKit server from day one. | Fallback transport if the phone becomes primary |
| Hand-rolled asyncio loop | Total timing control, but weeks spent rebuilding plumbing before work on the voice starts. | Rejected |
| Native full-duplex (Moshi / MoshiRAG) | Best innate timing, but weak reasoning and tool use, fills ~all 12 GB VRAM, and can't easily take in vault context. | Deferred. Can be A/B'd later against the same replay set. |
| Rewrite in Rust | The hot path is already C++/CUDA. Python glue is ~1–5 ms per turn. Voice models exist only in PyTorch. | Rejected. Profile first and port only proven hotspots. |

What we're building is a **modular full-duplex system**: audio flows both ways continuously, and our code decides when to speak, wait, duck or yield.

## 5. Architecture overview

```
 CLIENT (desktop browser now; phone browser later)
   headset mic ──WebRTC──►  ◄── assistant audio (client-side ducking)
                        │
 DESKTOP — Docker (WSL2 + GPU), the real-time loop
 ┌─────────────────────────────────────────────────────────────────┐
 │ Pipecat pipeline                                                │
 │  raw audio ─┬─► Silero VAD ─► Smart Turn (CPU, audio-based)     │
 │             ├─► mood + laughter tagger (CPU, audio-based)       │
 │             └─► streaming STT (GPU) ─► transcript revisions(id) │
 │                         │                    │                  │
 │                         │                    └─► speculative    │
 │                         ▼                        vault search ──┼──┐
 │  Floor controller (state machine: listen / maybe-backchannel /  │  │
 │      user-done / speaking / ducked / yielded)                   │  │
 │                         ▼                                       │  │
 │  LLM via llama-server (~8B Q4): speculative drafts keyed by     │  │
 │      revision id; <wait>; spoken style + [tags]; bridging line  │  │
 │                         ▼                                       │  │
 │  TTS (bake-off winner; Chatterbox Turbo first candidate)        │  │
 │      + pronunciation lexicon + cue player (sound library)       │  │
 │  GPU arbiter: playback-buffer-low ⇒ TTS has priority            │  │
 │  Metrics + session recorder (turn-by-turn, local disk)          │  │
 └──────────────────────────┬──────────────────────────────────────┘  │
           session end ⇒ summarize on desktop GPU                     │
                            ▼                       REST (keep-alive) │
 LAPTOP — Linux Mint, 24/7 knowledge hub ("vault-hub")  ◄─────────────┘
 ┌─────────────────────────────────────────────────────────────────┐
 │ Vault (Markdown, source of truth)  ◄── single write API         │
 │ Watcher (debounced) ─► indexer ─► SQLite (FTS5 + sqlite-vec)    │
 │ Hybrid search (RRF) + 1-hop [[link]] expansion + metadata filter│
 │ Memory writer: session summaries, Profile.md, lexicon           │
 │ Raw transcript archive                                          │
 │ REST API (voice + agents) · MCP server (thin wrapper, same core)│
 └─────────────────────────────────────────────────────────────────┘
```

### Placement rule
Anything on the live hot path runs on the **desktop**. Anything that is knowledge, tools or background work runs on the **laptop**. Moving the orchestrator to the laptop was considered and rejected: it adds network hops and failure points, and frees almost nothing (the bottleneck is GPU, not CPU).

## 6. Desktop: the real-time loop

### 6.1 Client and transport
- A browser page using Pipecat's WebRTC transport (SmallWebRTC; no separate media server). The browser does mic capture and playback; the server never touches audio devices.
- **Ducking happens on the client.** When the server signals "likely user speech," the client lowers playback volume within ~1 audio frame. On a resume signal it restores volume; on cancel it flushes its buffer. This avoids the gap between a server-side cancel and audio already buffered in the browser.
- The client reports a playback cursor (which phrase and offset is audible right now) back to the server. This drives context trimming (6.6) and barge-in metrics.

### 6.2 Listening
- Raw audio fans out three ways:
  1. **Silero VAD** for speech/silence.
  2. **Smart Turn** (pipecat-ai/smart-turn, on CPU), run on silence onset, using the audio itself (rhythm and intonation). It decides "done" vs "still thinking."
  3. **Mood and laughter tagger** on CPU. It produces a per-turn tag such as `[user: tired, amused]` and a "user laughed" event.
- **Streaming STT** on GPU. Bake-off candidates: faster-whisper large-v3-turbo (int8) and Parakeet. Whisper is the expected winner for the user's accented English with local names.
- **Vocabulary hints:** the hub provides a word list (place names, people), passed to STT as an initial prompt or word boosting.
- Every transcript update carries a monotonically increasing **revision id**.

### 6.3 Floor controller (turn-taking policy)
The floor controller is a state machine owning every speak/wait/duck/yield decision. It is isolated from Pipecat internals so it can be unit-tested with synthetic event streams.

- **User pauses mid-thought** (Smart Turn says not done): default is **silence**. A soft "mhm" is an optional cue, off by default (see 6.7).
- **User's turn is done:** commit the latest revision and play the prepared reply.
- **A fragment or filler gets committed anyway:** the LLM may return `<wait>`, which means say nothing and keep listening. There is never a "sorry, I don't get that" rule.
- **User speaks while the assistant speaks:**
  1. On likely speech onset, the server tells the client to **duck**.
  2. It then classifies the overlap once enough audio or transcript exists (~300 ms):
     - **Backchannel** ("yeah", "mhm", "right", laughter, cough): **resume** at full volume and keep going, *unless* the assistant had just asked a question or reached the end of its reply. In that case "yeah" is an answer and counts as a turn.
     - **Real interruption** ("wait…", "no…", substantive words): **cancel**. Flush client audio, stop LLM and TTS generation, trim the context (6.6), and take the user's turn. An "oh—" or "mm, okay" reaction is an optional cue, off by default.
  3. If neither is clear within a timeout, resume.

### 6.4 Speculation
- On silence onset, the LLM starts a **draft** for the current revision id. Draft audio is never played until the turn is committed.
- A new revision invalidates older drafts and their searches, even if they finish late. Results are discarded by revision id.
- Speculative work may *prepare* (search, draft text, pre-synthesize the first phrase). **Only a committed turn** may trigger an action, a tool with side effects, or a memory write.
- Speculative vault search runs on partial transcripts against the laptop hub. Results are attached to the draft for that revision.

### 6.5 LLM
- **Server:** llama.cpp `llama-server` (native Windows or in Docker), because it allows direct control of prompt caching and mid-generation cancel. Ollama stays acceptable for non-live tasks and as an early-phase stand-in.
- **Model:** an ~8B instruct model at Q4 with an ~8k context. Choose it by *tool-call reliability and spoken-style quality* in a small eval, not by leaderboards. A 12B model is an experiment only after VRAM is measured.
- **Prompt layout for caching** (most stable first):
  1. system persona and rules
  2. `Profile.md`
  3. rolling summary of older turns
  4. last ~15 turns verbatim
  5. retrieved vault snippets and mood tag
  6. current user turn
- **Persona rules:**
  - speak, don't write: short sentences, contractions, no lists, two to three sentences then offer more ("want the rest?")
  - mirror the user's energy
  - paraphrase rather than repeat when asked again
  - most turns do *not* end in a question; no A-or-B survey questions
  - nonverbal tags only where they genuinely belong
  - `<wait>` when the user isn't done
- **Tool calls:** when a tool is needed, the model first emits one on-topic **bridging line** (spoken immediately), then the tool call. If the tool is still running when the line ends, play a thinking cue or a varied short filler; never silence. Bridging phrases are varied and must not repeat within a session. (The tool mechanism is built now with vault search as the only tool; web, maps and menus come later.)

### 6.6 Context after interruption
- The client's playback cursor tells the server the last fully played phrase.
- The assistant's turn in context is trimmed to the phrases actually heard. A partly heard phrase is kept but marked `[interrupted]`, so the model knows the user heard only part of it.

### 6.7 Expressiveness layer
- **TTS:** chosen by the phase-0 bake-off (see 9). Candidates: Chatterbox Turbo (350M, inline tags such as `[laugh] [chuckle] [sigh] [gasp]`, vendor-stated ~2.3 GB VRAM and sub-200 ms), Dia2, Qwen3-TTS, and other Hugging Face finds, with Kokoro as the speed baseline. TTS sits behind an interface, so swapping it is a config change.
- **Chunking:** synthesize at clause or sentence boundaries. Don't split a correction ("Thursday… actually, Friday") across chunks where it would break prosody.
- **Pronunciation lexicon:** respelling map applied before TTS (e.g. "Cheras" → "CHEH-rahs"). It is sourced from the hub and grows when the user corrects a pronunciation.
- **Sound library (cue player):** pre-generated clips in the chosen voice.
  - Categories: backchannel (mhm, yeah), surprise (oh!), sympathy (aah, with falling pitch), amusement (chuckle, small laugh), thinking (hmm), breath.
  - Each clip has multiple takes, labelled by mood and intensity. No take repeats back-to-back, and each category has a per-session rate limit.
- **Every cue type is behind a feature flag, and all are OFF by default.** Each is turned on individually only after a listening test shows it improves the exchange. Silence is the baseline.
- **Mood mirroring:** the per-turn mood tag goes into the prompt. A detected user laugh lets the model use `[chuckle]` where it fits.

### 6.8 GPU arbitration
- STT, LLM and TTS share one GPU. Rule: **when the client playback buffer is running low, TTS has priority.** Speculative LLM drafting pauses or cancels until the buffer recovers.
- Phase 0 measures peak VRAM and playback gaps with all three models resident and generating concurrently.

### 6.9 Session recording and metrics
- Every turn is appended to a local session log on the desktop as it happens: transcript revisions, the committed turn, the reply as heard, tags, cues played and timings. It survives a crash.
- Raw audio for both channels is recorded (for replay testing).
- **Per-turn metrics:**
  - user end-of-speech → turn committed
  - → first LLM token
  - → **first audible sound** at the client
  - → **first useful words** (excluding bridging lines and cues)
  - barge-in: user speech onset → **audible duck at client** → audible silence on cancel
  - playback underruns
  - peak VRAM
- A **replay harness** feeds recorded user audio through the pipeline and produces the metrics, so changes can be regression-tested without a live human.

### 6.10 Session end
- Triggers: client disconnect, or 10 minutes idle.
- The desktop LLM (idle by then) produces a structured summary and fact list from the session log and POSTs it to the hub along with the raw transcript.
- If the desktop is busy or unavailable, the hub queues the raw transcript and processes it later. A CPU model fallback is optional.

## 7. Laptop: vault-hub (knowledge hub)

### 7.1 Vault layout and note conventions
The vault is empty today, so we define the convention now. Assistant-written notes:

```
vault/
  Assistant/
    Profile.md            # always-loaded user profile, short, curated
    Memory/               # one note per fact cluster / entity
      People/ Places/ Preferences/ Events/
    Sessions/YYYY/MM/     # per-session summaries
    Lexicon.md            # pronunciation + STT hint words
  (user and other agents' notes elsewhere)
```

Frontmatter on assistant-written notes:

```yaml
type: person | place | preference | event | session | profile
date: 2026-11-28
people: [Mom]
places: [Jalan Jasmin]
source: voice-session/<session-id>
```

Bodies are short factual lines with `[[links]]` to related entities.

### 7.2 Single write path
Agents (voice and others) **never write vault files directly**. All writes go through the hub's write API, which:
- applies the conventions
- merges facts into existing entity notes rather than creating duplicates
- writes atomically
- updates the index immediately

Human edits (via Obsidian, synced however the user chooses) are picked up by the watcher.

### 7.3 Indexing
- The watcher is debounced (waits ~2 s after the last change, and ignores temp and sync files) and re-indexes changed files incrementally.
- Chunking is by heading. Each chunk keeps its note path, heading path, frontmatter fields and outgoing links.
- Storage is SQLite, with FTS5 for keyword search and sqlite-vec for vectors. Brute-force vector search is fine at personal-vault scale.
- Embeddings use a small CPU model (bge-small class), with the model name and version stored per chunk. Changing the model triggers a full re-index.

### 7.4 Search
- Hybrid: FTS5 and vector results fused with reciprocal rank fusion.
- Optional metadata filter (e.g. `type: person`), and optional one-hop `[[link]]` expansion.
- **No cross-encoder reranker on the live path.**
- Target: **p95 under 50 ms end to end** from the desktop. That covers query embedding, search, link expansion and the HTTP response, measured as a whole before optimizing any one part.

### 7.5 Interfaces
- One core library, with two thin front ends:
  - **REST** for the voice loop (keep-alive connections)
  - **MCP** for other agents
- Endpoints (exact shapes defined in `contracts/`):
  - `search`
  - `get_note`
  - `profile`
  - `lexicon`
  - `write_memory`
  - `ingest_session`
  - `health`

### 7.6 Memory writer
- `ingest_session` stores the raw transcript, writes the session summary note, and merges facts into entity notes.
- It proposes edits to `Profile.md`, which is kept short (it is in every prompt).
- It adds new names to `Lexicon.md`.

## 8. Repository layout

One monorepo, so both sides and their contract stay in sync:

```
voice-assistant/
  contracts/      # OpenAPI / JSON schemas shared by both nodes
  voice/          # desktop: pipecat pipeline, floor controller, cues, client
  vault-hub/      # laptop: indexer, search, write API, MCP, memory writer
  bakeoff/        # phase-0 standalone TTS/STT/VRAM scripts
  replay/         # recorded sessions + harness
  docs/
```

All model choices (STT, LLM, TTS, embedding) are configuration, not code.

## 9. Phases and exit criteria

**Phase 0: Measure and choose the voice** (standalone scripts, no Pipecat)
- Record peak VRAM and free VRAM with a clean desktop, then with the candidate STT, LLM and TTS all resident and generating concurrently.
- TTS bake-off. **Exit:** a winner chosen on all three of:
  - **Blind listening test** (Astra's): the same words ("Oh, you did.") in three contexts, shuffled. The user identifies which context is which, and all three must sound like the same person.
  - Time to first audio.
  - Sustained real-time factor while the LLM runs.
- STT bake-off on the user's own speech with local names. **Exit:** chosen by word error rate on names plus latency.

**Phase 1: Live loop**
- Pipecat pipeline, client, streaming STT, Smart Turn, LLM, TTS, floor controller, duck/cancel barge-in, context trimming, metrics and session recording.
- **Exit:** the **replay acceptance test** (below) passes, and first audible sound is ≤ ~900 ms p50.

**Phase 2: Speculation and GPU arbitration**
- Revision-id drafts and the playback-priority rule.
- **Exit:** latency improves on the replay set with no increase in playback underruns.

**Phase 3: Vault-hub and memory**
- Laptop hub, write API, indexing, search (p95 < 50 ms), profile, lexicon, session ingest, and the vault-search tool with a bridging line.
- **Exit:** a fact from session N is correctly used in session N+1.

**Phase 4: Expressiveness cues**
- Sound library generation, then cues enabled one at a time behind flags, each kept only if it passes a listening comparison.
- Mood and laughter tagging, and the pronunciation lexicon.

**Later:** external tools (web search, maps, menus), the phone client (LiveKit if needed), and Moshi A/B on the same replay set.

### Replay acceptance test (realism)
The assistant explains something.
1. The user says a quiet "yeah" mid-reply. **Pass:** it keeps talking (volume may dip and recover).
2. Later the user says "wait — I meant Friday." **Pass:** it yields, and its next reply reflects only what was actually heard.
3. The user pauses halfway through the next thought. **Pass:** it stays silent and does not take the turn.

A system can hit the latency target and still fail this test. Both are required.

## 10. Risks

| Risk | Mitigation |
|---|---|
| VRAM doesn't fit (7.1 GB was free in an earlier reading) | Phase 0 measures first. Levers: smaller LLM, a smaller TTS such as Kokoro, STT on CPU or a smaller model. |
| GPU contention causes audio stutter | Playback-priority arbitration, with underruns measured. |
| Chatterbox tags are hit-or-miss | Bake-off. Sound-library clips as a fallback for nonverbals. |
| Cues become tics | Off by default; one at a time; rate limits; take variation. |
| Smart Turn misjudges this user's pauses | Measured on replay. Tunable thresholds. Future option: fine-tune on the user's own recordings. |
| Pipecat's built-in interruption logic conflicts with the floor controller | The floor controller owns decisions; Pipecat's defaults are disabled or overridden where needed. |
| Windows/Docker GPU and audio quirks | Audio stays in the browser. Server components run in Docker with GPU. llama-server may run natively. |
| Laptop runs 24/7 without a charge limit | Optional smart plug cycling 40–80%. Low priority. |

## 11. Decisions by Claude (user may override)
- Run the LLM on llama-server rather than Ollama for the live loop.
- Start at an ~8B LLM; 12B is experimental.
- Summarize sessions on the desktop GPU and store them on the laptop.
- Single write API for the vault; the note conventions in 7.1.
- SQLite with FTS5 and sqlite-vec, a bge-small-class CPU embedder, no reranker on the live path.
- Monorepo layout.
- 10-minute idle as session end.

## 12. Resolved after builder review (Claude's calls unless marked)

**Human checkpoints and pass rules.** The user is needed at batched checkpoints only:
- recording the replay set
- the TTS blind test
- the STT name recordings
- Phase 4 cue comparisons

Everything else has automated gates.

- **TTS blind test** (proposed by the user's other assistant): 3 sentences (e.g. "Oh, you did.") × 3 contexts (good news, being corrected, skeptical). Each is generated with its context and delivery direction, giving 9 clips, played shuffled. **Pass:** the user labels at least 7 of 9 correctly, and rates "same person" at 4/5 or higher.
- **Automated TTS gates:**
  - time to first audio ≤ 300 ms
  - real-time factor ≤ 0.5 (at least 2× faster than playback) *while the LLM is generating*
  - fits the measured VRAM budget
- **Tie-break:** blind-test score, then time to first audio.
- **STT gate:** name word error rate on the user's recording of about 30 sentences containing local names; lowest wins if p50 partial latency ≤ 300 ms.

**Replay set.**
- Phase 1 includes a small **recording tool**. It plays an assistant reply and records the user's scripted interjections, timestamped relative to playback position.
- The replay harness re-injects user segments at the same playback offsets.
- **Initial set:** 10 scripted scenarios (the three acceptance cases plus pauses, fillers, laughter, corrections and local names), recorded once by the user. The ChatGPT session audio is optional extra material, not required.

**Memory writes.**
- Fact merges and `Profile.md` updates are applied automatically.
- Every change is appended to `Assistant/Changelog.md` with its source session, so it can be reviewed and reverted in Obsidian.
- Spoken "forget that" and corrections ("no, my mom's trip is nine days") are supported through `write_memory` with a delete or replace operation.

**Vault and sync.**
- The vault is new. It lives on the laptop as the source of truth.
- If the user edits it in Obsidian on the desktop, sync is via **Syncthing**. The watcher ignores `.syncthing.*`, `~syncthing~*` and `*.sync-conflict-*` files.
- The write API writes atomically (temp file and rename) and skips merging into a file modified by a human in the last 5 s (it retries later).

**Other agents and access.**
- Agents mainly run on the desktop, so MCP uses the **HTTP (streamable) transport**, not stdio.
- REST and MCP are LAN-only, with one shared bearer token from config.
- No exposure outside the LAN. The phone client will need HTTPS for mic access; that is solved in the phone phase (e.g. Tailscale or a local certificate), not now.

**GPU budget (user-decided).**
- Latest reading: **5.45 GiB free, 6.54 GiB in use**, mostly desktop apps (Chrome about 679 MiB) plus memory of unclear ownership.
- Phase 0 measures after a reboot with only the client browser open.
- Heavy GPU apps are closed while using the assistant.
- If the models don't fit, **cut LLM size first** (for example down to a 4B-class model). Keep the expressive TTS and accurate STT.
- **After a reboot, 10,505 MiB was free** (1,493 MiB used). The user's existing 12B setup (gemma4-12b-otto: Q8 KV cache, flash attention, MTP speculative drafter) uses about 7.8 GB and generates about 100 tok/s.
- With STT (~1.5–2 GB) and TTS (~2.3 GB), the 12B does **not** fit (~11.6–12.1 GB). The starting point is therefore an ~8B model using the same tricks: speculative decoding, Q8 KV cache and flash attention.
- Ollama is acceptable for the live loop if mid-stream cancel (closing the request) proves reliable in Phase 1. Otherwise use llama-server.

**Expresso as a voice source.**
- Expresso (speechbot.github.io/expresso, CC BY-NC 4.0, fine for personal use) provides the same speakers in multiple styles (e.g. default, happy, sad, whisper, laughing, confused), plus improvised dialogues containing real nonverbals.
- Use 1: **style-specific reference clips from one speaker.** A calm clip by default; amused or sympathetic clips for matching moods. The blind test must confirm it still sounds like the same person.
- Use 2: **the sound library may use real recorded backchannels, laughs and breaths** cut from that speaker's Expresso audio, instead of synthesized ones.
- **Human anchor in the bake-off:** Expresso has read sentences recorded in several styles. Synthesize the same sentence text with each candidate and mix the real Expresso recording into the blind listening set. How often the user can't pick out the real human is the "how close to Expresso" score.
- LibriTTS-R (clean audiobook narration, CC BY 4.0, thousands of speakers) is an alternative source for the calm base identity if no Expresso female speaker suits. It offers little emotional range.
- Use 3 (later, only if zero-shot cloning falls short): LoRA fine-tune of the chosen small TTS on that speaker's Expresso data. A 350M-class model is feasible to fine-tune on the 12 GB card. **Not part of the initial plan.**

**Voice (user-decided).**
- US English accent, female, calm.
- Zero-shot cloned from a 10–15 s reference clip by the chosen TTS.
- The user sources 3–5 candidate clips from consented or openly licensed sources (Kokoro voices as seeds, LibriVox/LibriTTS-R/Hi-Fi TTS narrators, Expresso). Each clip is a bake-off entry.
- No celebrity or unconsented voices.

**Licensing.** For personal use, so licence isn't a bake-off filter. Each candidate's licence is still recorded in the bake-off report.

## 13. Decisions from the 2026-11-29 review (supersede earlier sections where they conflict)

**Identity and intent (user-decided)**
- The assistant is named **Kira**. The goal is to be as close to a human conversation as possible. Realism beats speed: slow replies are acceptable on complex turns, but playback must never stutter.
- Default personality: calm, dry, brief, and mirroring the user's energy. Kira has her own context-driven emotions (amused, surprised, sympathetic, mildly teasing) within a calm range. She is never cold or annoyed toward the user unless the user explicitly asks for that (for example "be blunt", "roast me"). The option exists but is rarely used.
- Reuse of components in other projects is out of scope until there is a finished product.

**Listening and sessions (user-decided)**
- No wake word. Once started, Kira listens continuously until paused, either with the page's pause button or by saying "Kira, pause". Resuming needs the button, because a paused mic is not processed.
- All speech on the headset mic is treated as meant for Kira. Fragments and thinking aloud get silence or `<wait>`.
- **A session ends** on any of: paused for more than 15 minutes, page closed, or 10 minutes of silence. The next speech starts a new session, which still has memory through the hub. This replaces the 6.10 trigger list.
- Text transcripts are always kept. Raw audio of both channels is also kept for now (the user may restrict this later).

**GPU (user-decided)**
- Starting Kira unloads **all** Ollama models (`keep_alive: 0` for every loaded model). Kira holds the GPU while listening or briefly paused, and releases it after 15 minutes paused. The other tool reloads its models on its own.

**Latency target (user-decided, replaces the ~900 ms goal and the TTS gates in section 12)**
- Up to about **1.5 s** from end of user speech to Kira's first sound is acceptable when it buys a better voice. TTS time to first audio may go up to **~500 ms** if the voice is clearly more natural. Naturalness (the blind test) outranks speed in the bake-off decision.
- The real-time factor gate stays: TTS must outrun playback while the LLM is generating, because stutter is never acceptable.

**Cover lines and tools (user-decided, refines 6.5)**
- Read-only lookups (vault search now; web, maps and food search later) may start speculatively before the user finishes. Actions with side effects still need a committed turn.
- While a lookup runs, Kira speaks a cover line. A cover line uses only general, true knowledge. Example for "food in Bukit Bintang": "Bukit Bintang's got a lot of really good food stalls." It never states a specific name, price, hour or fact that the results could contradict.
- Generic lines such as "let me take a look", "let me find that for you" and "I couldn't find that" are valid cover lines and a safety net. The rule is variety: no phrase repeats back to back, and each phrase has a per-session limit.
- The cover line is used when the answer won't be ready almost immediately. A fast answer comes without filler.

**Backchannel classification (Claude's call, fixes M3)**
- An overlap that starts like a backchannel is not settled at the 300 ms window alone. While playback is ducked and resumed, the overlap stays under review until the user's speech ends. If later words make it substantive ("yeah, but no…"), the reply is cancelled then and the full overlap text becomes the user's turn. The M3 plan must be updated for this before it is built.

**Voice (user-decided)**
- Expresso female speakers **ex02** and **ex04** are the preferred reference voices. A builder cuts calm-style candidate clips from both; the user picks in one listening sitting. LibriTTS-R stays as plan B only.

**Vault and laptop (user-decided)**
- The laptop (Linux Mint; SSH details in the git-ignored `LOCAL.md`) holds the real vault as the source of truth and serves REST and MCP for current and future agents.
- The desktop gets a read/edit copy via Syncthing, in a new folder **outside OneDrive**. The existing empty OneDrive vault is not used.

**Repositories (user-decided; contract ownership is Claude's call)**
- The vault-hub (M2) is **not built in this repo**. It is handed to the user's existing **V4ULT** project (`github.com/kihurn/V4ULT`, React + PocketBase today), whose own chat decides the stack and whether the hub lives inside V4ULT or beside it. The handoff prompt is `docs/handoffs/v4ult-hub.md`.
- **The contract stays in this repo**: `contracts/src/va_contracts/hub.py` (M0) is the source of truth for routes, JSON shapes and auth. The hub, in whatever stack, must pass a contract test against it. Contract changes are proposed to the Kira project manager, never edited by the hub side.
- The M2 plan stays as a reference for behaviour and gates (written for Python and FastAPI; the stack may change, the gates may not).
- This repo is on GitHub (`kihurn/Kira`). Commits and PRs carry no AI attribution lines. Pushing is automatic.

**Build process (user-decided)**
- Order: M0, then M1 (bake-off), with M2 and M3 built in parallel while M1 waits on the user's listening and recording sittings.
- The Opus session is project manager and reviewer. Each module is built by a separate Sonnet session on its own branch. A separate integration session merges the branches, and the Opus session reviews it.
- Only the riskiest sessions get an Opus advisor: M3 (turn-taking logic) and the integration session. Other builders run without it, to save tokens.
- Sol and Astra are used through the user, who relays exact prompts written by the project manager. Astra does the listening critique.

## 14. Left to the builder
- The specific ~8B LLM and embedding model, within the stated criteria.
- Exact thresholds (duck sensitivity, the ~300 ms classification window, debounce timings), tuned against the replay set.
- Whether llama-server runs natively on Windows or in Docker.
- The internal API shapes in `contracts/`, consistent with 7.5.
- The mood and laughter classifier models (CPU, small).
