Measured 2026-11-29 and 2026-11-30 on the desktop (RTX 4070 SUPER, driver 617.14). Preliminary: the listening
test and the STT recordings are not done.

**Runs and gates**

- Top-level results use qwen3-vl:8b, `llm4b/` uses qwen3-vl:4b. Both count for the decision: a
  passing 8b run is preferred, else a passing 4b run.
- An entry is live-viable with TTFA p50 up to 1.1 s, RTF p95 under 1.0 and memory within
  the limit with at least one LLM size; the blind winner is picked among those. TTFA 0.5 s
  and RTF 0.5 are reported as preferred.
- TTFA and RTF are gated on the pass with the LLM generating and STT loaded but idle. The "STT
  also busy" columns are information only: STT and TTS run together only during barge-in. The
  memory gate still uses the highest peak of both passes. The JSON does not keep the idle-pass
  peak separately (see XTTS-v2 below for the one case where that may matter).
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

**XTTS-v2** (coqui-tts 0.28.0, streaming)

- Licence: Coqui Public Model License 1.0.0, non-commercial use only, covering the model
  and its output (so the listening clips too). Accepted by the user on 2026-11-30 for
  personal, non-commercial use. Terms: https://tts-hub.github.io/cpml/LICENSE.txt
- coqui-tts downloads the weights (about 2.1 GB) from `tts-hub/XTTS-v2`, a copy based on
  `coqui/XTTS-v2`. Its model.pth differs from the original by 265 bytes.
- Live-viable with the 4b LLM for both voices.
- Loading it needs the licence acceptance in each environment (`COQUI_TOS_AGREED=1`; no
  `tos_agreed.txt` was written). Without it the load stops at an interactive prompt, which
  would hang a server. The pytest speech test skips for the same reason.
- The 8b overage is smaller than the swing in memory the desktop used before runs that day
  (about 740 to 1,480 MiB; these two started at 1,442 and 1,273), so 8b is marginal.
- With the 8b LLM it is over the memory limit by 6 MiB (ex02) and 112 MiB (ex04). The
  recorded peak spans both passes and the STT-busy pass reached it, so the JSON cannot show
  whether the STT-idle pass was over. For ex02 the choice between 8b and 4b may depend on
  this; its viability does not.
- With STT also busy, first audio takes about 3 s and RTF p95 is about 3.5 to 4.
- In a transcription check of all 51 listening clips, one XTTS ex04 clip came out garbled
  ("timer duration" heard as "timeration"). It was left in, as the model produced it.

**Candidates skipped, because they need other pins** (torch 2.6.0, transformers 5.2.0, numpy < 2)

- qwen-tts (official Qwen3-TTS): transformers==4.57.3. qwen3-tts-streaming: transformers < 5.
  faster-qwen3-tts: transformers >= 5.15.1.
- chatterbox-streaming fork: transformers==4.46.3, and it installs the same `chatterbox` module.
- pocket-tts: numpy >= 2. neutts: numpy >= 2.2 and torch >= 2.8.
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
