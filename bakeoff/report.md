# M1 bake-off report (PRELIMINARY)

## Decision

| TTS | Voice entry | LLM | STT | All gates passed |
| --- | --- | --- | --- | --- |
| not decided | not decided | not decided | not decided | no |

- TTS not decided: the blind test has not been scored.
- STT not decided: no STT results yet.

## TTS speed and memory

Live-viable (decides): TTFA p50 ≤ 1.1 s, RTF p95 < 1.0 while the LLM generates, peak GPU memory ≤ 11264 MiB, LLM fully on the GPU. Preferred (information): TTFA p50 ≤ 0.5 s and RTF p95 ≤ 0.5. A non-streaming adapter's TTFA is the time for the whole utterance.

| Run | Adapter | Entry | LLM | Streams | TTFA p50/p95 s | RTF p50/p95 | Peak MiB | Headroom MiB | Live-viable | Preferred gates failed | STT also busy: TTFA / RTF p95 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| main | kokoro | builtin | qwen3-vl:8b-instruct (42.5 tok/s) | yes | 0.126 / 0.163 | 0.060 / 0.094 | 9747 | 1517 | yes | none | 0.671 / 0.431 |
| main | kokoro | expresso_ex02 | qwen3-vl:8b-instruct (49.5 tok/s) | yes | 0.120 / 0.133 | 0.058 / 0.065 | 9637 | 1627 | yes | none | 0.655 / 0.451 |
| main | kokoro | expresso_ex04 | qwen3-vl:8b-instruct (40.3 tok/s) | yes | 0.120 / 0.238 | 0.057 / 0.141 | 9609 | 1655 | yes | none | 0.481 / 0.396 |
| main | voxcpm15 | expresso_ex02 | qwen3-vl:8b-instruct (41.3 tok/s) | yes | 0.174 / 1.337 | 1.551 / 1.754 | 11607 | -343 | no: rtf, vram | rtf, vram | 0.472 / 4.682 |
| main | xtts-v2 | expresso_ex02 | qwen3-vl:8b-instruct (38.9 tok/s) | yes | 0.434 / 0.529 | 0.488 / 0.595 | 11270 | -6 | no: vram | rtf, vram | 3.385 / 3.998 |
| main | xtts-v2 | expresso_ex04 | qwen3-vl:8b-instruct (39.4 tok/s) | yes | 0.427 / 0.511 | 0.472 / 0.554 | 11376 | -112 | no: vram | rtf, vram | 3.261 / 3.850 |
| llm4b | chatterbox-turbo | expresso_ex02 | qwen3-vl:4b-instruct (65.1 tok/s) | no | 1.042 / 1.206 | 0.538 / 0.610 | 10095 | 1169 | yes | ttfa, rtf | 6.163 / 4.776 |
| llm4b | chatterbox-turbo | expresso_ex04 | qwen3-vl:4b-instruct (64.8 tok/s) | no | 0.926 / 1.285 | 0.560 / 0.573 | 9970 | 1294 | yes | ttfa, rtf | 6.202 / 3.863 |
| llm4b | kokoro | builtin | qwen3-vl:4b-instruct (84.8 tok/s) | yes | 0.114 / 0.144 | 0.056 / 0.079 | 7049 | 4215 | yes | none | 0.694 / 0.441 |
| llm4b | kokoro | expresso_ex02 | qwen3-vl:4b-instruct (82.0 tok/s) | yes | 0.119 / 0.128 | 0.059 / 0.070 | 7210 | 4054 | yes | none | 0.657 / 0.420 |
| llm4b | kokoro | expresso_ex04 | qwen3-vl:4b-instruct (82.7 tok/s) | yes | 0.119 / 0.130 | 0.057 / 0.070 | 7132 | 4132 | yes | none | 0.598 / 0.449 |
| llm4b | voxcpm15 | expresso_ex02 | qwen3-vl:4b-instruct (76.3 tok/s) | yes | 0.367 / 0.419 | 1.331 / 1.425 | 9785 | 1479 | no: rtf | rtf | 1.299 / 4.568 |
| llm4b | voxcpm15 | expresso_ex04 | qwen3-vl:4b-instruct (75.0 tok/s) | yes | 0.366 / 0.411 | 1.398 / 1.493 | 10020 | 1244 | no: rtf | rtf | 1.146 / 4.855 |
| llm4b | xtts-v2 | expresso_ex02 | qwen3-vl:4b-instruct (66.8 tok/s) | yes | 0.416 / 0.431 | 0.472 / 0.481 | 9037 | 2227 | yes | none | 2.954 / 3.451 |
| llm4b | xtts-v2 | expresso_ex04 | qwen3-vl:4b-instruct (68.0 tok/s) | yes | 0.425 / 0.461 | 0.486 / 0.517 | 8855 | 2409 | yes | rtf | 3.024 / 3.618 |
| tmpref | chatterbox-turbo | tmp_kokoro | qwen3-vl:8b-instruct (38.1 tok/s) | no | 0.933 / 1.270 | 0.555 / 0.752 | 11857 | -593 | no: vram | ttfa, rtf, vram | 10.724 / 7.589 |
| tmpref | chatterbox-turbo | tmp_kokoro | qwen3-vl:4b-instruct (63.8 tok/s) | no | 0.901 / 1.185 | 0.534 / 0.556 | 9974 | 1290 | yes | ttfa, rtf | 5.637 / 4.040 |
| tmpref | kokoro | tmp_kokoro | qwen3-vl:8b-instruct (49.2 tok/s) | yes | 0.123 / 0.133 | 0.059 / 0.071 | 9842 | 1422 | yes | none | 0.521 / 0.396 |
| tmpref | kokoro | tmp_kokoro | qwen3-vl:4b-instruct (82.0 tok/s) | yes | 0.110 / 0.121 | 0.054 / 0.064 | 7597 | 3667 | yes | none | 0.634 / 0.492 |
| vox_steps10 | voxcpm15 | expresso_ex02 | qwen3-vl:4b-instruct (77.4 tok/s) | yes | 0.494 / 0.768 | 1.912 / 2.020 | 9784 | 1480 | no: rtf | rtf | 1.347 / 6.937 |
| vox_steps10 | voxcpm15 | expresso_ex02 | qwen3-vl:8b-instruct (39.8 tok/s) | yes | 0.218 / 0.521 | 2.064 / 2.642 | 11796 | -532 | no: rtf, vram | rtf, vram | 1.803 / 7.203 |
| vox_steps10 | voxcpm15 | expresso_ex04 | qwen3-vl:4b-instruct (78.9 tok/s) | yes | 0.465 / 0.525 | 1.922 / 2.024 | 9821 | 1443 | no: rtf | rtf | 1.336 / 6.720 |
| vox_steps10 | voxcpm15 | expresso_ex04 | qwen3-vl:8b-instruct (40.1 tok/s) | yes | 0.265 / 1.453 | 2.107 / 2.600 | 11688 | -424 | no: rtf, vram | rtf, vram | 1.701 / 7.210 |

## Measured VRAM

The card has 12282 MiB. Headroom above is against the limit.

| Run folder | Models | Clean used MiB | STT + TTS resident MiB | All three, peak MiB |
| --- | --- | --- | --- | --- |
| main | kokoro builtin + qwen3-vl:8b-instruct | 830 | 2789 | 9747 |
| main | kokoro expresso_ex02 + qwen3-vl:8b-instruct | 934 | 2736 | 9637 |
| main | kokoro expresso_ex04 + qwen3-vl:8b-instruct | 811 | 2736 | 9609 |
| main | voxcpm15 expresso_ex02 + qwen3-vl:8b-instruct | 801 | 4832 | 11607 |
| main | xtts-v2 expresso_ex02 + qwen3-vl:8b-instruct | 1442 | 4545 | 11270 |
| main | xtts-v2 expresso_ex04 + qwen3-vl:8b-instruct | 1273 | 4493 | 11376 |
| llm4b | chatterbox-turbo expresso_ex02 + qwen3-vl:4b-instruct | 1120 | 5538 | 10095 |
| llm4b | chatterbox-turbo expresso_ex04 + qwen3-vl:4b-instruct | 1143 | 5561 | 9970 |
| llm4b | kokoro builtin + qwen3-vl:4b-instruct | 777 | 2731 | 7049 |
| llm4b | kokoro expresso_ex02 + qwen3-vl:4b-instruct | 880 | 2859 | 7210 |
| llm4b | kokoro expresso_ex04 + qwen3-vl:4b-instruct | 799 | 2745 | 7132 |
| llm4b | voxcpm15 expresso_ex02 + qwen3-vl:4b-instruct | 801 | 4832 | 9785 |
| llm4b | voxcpm15 expresso_ex04 + qwen3-vl:4b-instruct | 743 | 4804 | 10020 |
| llm4b | xtts-v2 expresso_ex02 + qwen3-vl:4b-instruct | 1332 | 4525 | 9037 |
| llm4b | xtts-v2 expresso_ex04 + qwen3-vl:4b-instruct | 1278 | 4534 | 8855 |
| tmpref | chatterbox-turbo tmp_kokoro + qwen3-vl:8b-instruct | 1043 | 5460 | 11857 |
| tmpref | chatterbox-turbo tmp_kokoro + qwen3-vl:4b-instruct | 1160 | 5449 | 9974 |
| tmpref | kokoro tmp_kokoro + qwen3-vl:8b-instruct | 1048 | 2973 | 9842 |
| tmpref | kokoro tmp_kokoro + qwen3-vl:4b-instruct | 1036 | 3071 | 7597 |
| vox_steps10 | voxcpm15 expresso_ex02 + qwen3-vl:4b-instruct | 799 | 4830 | 9784 |
| vox_steps10 | voxcpm15 expresso_ex02 + qwen3-vl:8b-instruct | 894 | 5186 | 11796 |
| vox_steps10 | voxcpm15 expresso_ex04 + qwen3-vl:4b-instruct | 926 | 4901 | 9821 |
| vox_steps10 | voxcpm15 expresso_ex04 + qwen3-vl:8b-instruct | 880 | 4941 | 11688 |

## Blind listening test

Not done yet.

## STT

Not done yet.

## Licences

| Candidate | Licence |
| --- | --- |
| Kokoro-82M (TTS) | Apache-2.0 |
| Chatterbox Turbo (TTS) | MIT |
| VoxCPM1.5 (TTS, not in the listening test) | Apache-2.0 |
| XTTS-v2 (TTS) | Coqui Public Model License, non-commercial; accepted 2026-11-30 |
| faster-whisper large-v3-turbo (STT) | MIT |
| Expresso (reference voices, anchors) | CC BY-NC 4.0, personal use only |

## Notes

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
