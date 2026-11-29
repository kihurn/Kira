Measured 2026-11-29 on the desktop (RTX 4070 SUPER, driver 617.14). Preliminary: the listening
test and the STT recordings are not done.

**Runs and gates**

- Top-level results use qwen3-vl:8b, `llm4b/` uses qwen3-vl:4b. Both count for the decision: a
  passing 8b run is preferred, else a passing 4b run.
- An entry is live-viable with TTFA p50 up to 1.1 s, RTF p95 under 1.0 and memory within
  the limit with at least one LLM size; the blind winner is picked among those. TTFA 0.5 s
  and RTF 0.5 are reported as preferred.
- TTFA and RTF are gated on the pass with the LLM generating and STT loaded but idle. The "STT
  also busy" columns are information only: STT and TTS run together only during barge-in. The
  memory gate still uses the highest peak of both passes. No decisive verdict depends on that:
  the only deciding run over the limit (VoxCPM ex02, 8b) peaked higher with STT idle (11,607 MiB
  against 11,599). The JSON does not keep the idle-pass peak separately.
- Not gating, listed for comparison: `tmpref/` (Kokoro-made reference clip) and `vox_steps10/`
  (VoxCPM at 10 diffusion steps).

**Chatterbox Turbo** (chatterbox-tts 0.1.7, not streaming)

- With Expresso voices and the 4b LLM it fails TTFA and RTF (p50 about 0.9 to 1.0 s, RTF about
  0.54 to 0.56). With the LLM idle it measured TTFA p50 0.77 s and RTF p50 0.44 (temporary
  reference voice).
- With the 8b LLM the Expresso runs have no result: nothing came back within 300 s, with about
  11,850 to 11,870 MiB of 12,282 in use. An earlier unbounded run in this state, with about
  2.2 GB already used by desktop apps, needed 80 to 160 s per token. That is Windows paging GPU
  memory.

**VoxCPM 2.0.3, model VoxCPM1.5** (streaming, Apache-2.0)

- Left out of the listening test: not live-viable. Its rows stay for information.
- First audio is within the gate, but it generates slower than playback while the LLM runs, so it
  would stutter. This holds at 5 diffusion steps (the setting benched)
  and at the library default of 10.
- With the LLM idle, one short sentence: RTF 1.90 at 10 steps and 0.52 at 5 when streaming, 0.96
  and 0.65 without streaming.
- `expresso_ex04` with the 8b LLM at 5 steps has no result: nothing within 300 s, 11,756 MiB in
  use. The other 8b VoxCPM runs peaked above the memory limit.
- `torch.compile` (the library's `optimize=True`) was left off: no C++ compiler on this machine.

**Candidates skipped, because they need other pins** (torch 2.6.0, transformers 5.2.0, numpy < 2)

- qwen-tts (official Qwen3-TTS): transformers==4.57.3. qwen3-tts-streaming: transformers < 5.
  faster-qwen3-tts: transformers >= 5.15.1.
- chatterbox-streaming fork: transformers==4.46.3, and it installs the same `chatterbox` module.
- pocket-tts: numpy >= 2. neutts: numpy >= 2.2 and torch >= 2.8.
- XTTS-v2 (coqui-tts 0.28.0) fits the pins and has an adapter. Its weights are under the
  Coqui Public Model License; they are not downloaded and it is not benched until the user
  accepts that licence.
- Adding VoxCPM moved one indirect package back (fsspec 2026.9.0 to 2025.3.0).

**Other**

- Kokoro has fixed voices and ignores the reference clip and style, so it is the speed baseline.
  Its `expresso_*` rows are the same voice as `builtin`.
- Both LLMs are vision-language models, the only candidates of their size already pulled.
  Context length was 4,096 per request (the server default on this machine is 32,768).
- Ollama models were unloaded before every run.
- STT check on synthetic (Kokoro) speech only, not a result: name error rate 0.243, WER 0.061,
  p50 0.273 s on 3 s clips with an idle GPU.
- Parakeet: not added. `nemo_toolkit[asr]` 3.0.0 resolves with the pins of that time on Windows,
  but installing and running it is untested.
