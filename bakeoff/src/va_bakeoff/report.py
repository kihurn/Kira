"""va-bakeoff-report: apply the gates and tie-breaks and write bakeoff/report.md."""

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

from va_bakeoff.blind.generate import FILLED_MANIFEST
from va_bakeoff.blind.manifest import TrialKey, load_manifest
from va_bakeoff.blind.score import EntryScore, anchor_report, score
from va_bakeoff.config import BakeoffSettings

GPU_TOTAL_MIB = 12282
LICENCES = {
    "Kokoro-82M (TTS)": "Apache-2.0",
    "Chatterbox Turbo (TTS)": "MIT",
    "faster-whisper large-v3-turbo (STT)": "MIT",
    "Expresso (reference voices, anchors)": "CC BY-NC 4.0, personal use only",
}


@dataclass
class Decision:
    tts_adapter: str | None
    voice_entry: str | None
    stt_adapter: str | None
    reasons: list[str]
    all_gates_passed: bool
    llm_model: str | None = None  # the LLM the chosen TTS result was measured with


def _pick_tts(
    tts_results: list[dict], blind_scores: dict[tuple[str, str], EntryScore], reasons: list[str]
) -> tuple[dict | None, bool]:
    # one result per entry: a passing run if any, else the one failing fewest gates.
    # Among equals the first listed wins, so callers list the preferred (larger) LLM first.
    runs: dict[tuple[str, str], list[dict]] = {}
    for r in tts_results:
        runs.setdefault((r["adapter"], r["voice_entry"]), []).append(r)
    results = {
        key: min(rs, key=lambda r: (not r["passed"], sum(not ok for ok in r["gates"].values())))
        for key, rs in runs.items()
    }
    if not blind_scores:
        reasons.append("TTS not decided: the blind test has not been scored.")
        return None, False
    for adapter, entry in blind_scores.keys() - results.keys():
        reasons.append(f"Incomplete: no bench result for {adapter}/{entry}.")
    complete = blind_scores.keys() <= results.keys()

    def rank(key: tuple[str, str]) -> tuple:
        blind = blind_scores[key]
        # blind-test score decides; time to first audio only breaks ties
        return (-blind.correct / blind.total, -blind.same_person_mean, results[key]["ttfa_p50_s"])

    candidates = sorted(blind_scores.keys() & results.keys(), key=rank)
    passing = [k for k in candidates if results[k]["passed"] and blind_scores[k].passed]
    if passing:
        winner = passing[0]
        blind = blind_scores[winner]
        reasons.append(
            f"TTS {winner[0]}/{winner[1]}: passes every gate with {results[winner]['llm_model']}; "
            f"blind {blind.correct}/{blind.total}, "
            f"same person {blind.same_person_mean:.2f}, TTFA p50 "
            f"{results[winner]['ttfa_p50_s']:.3f} s."
        )
        return results[winner], complete
    if not candidates:
        return None, False
    best = candidates[0]
    failed = [gate for gate, ok in results[best]["gates"].items() if not ok]
    if not blind_scores[best].passed:
        failed.append("blind")
    reasons.append(
        f"No TTS entry passed every gate. Best by blind score: {best[0]}/{best[1]} "
        f"(with {results[best]['llm_model']}), which failed: {', '.join(failed)}. "
        "This needs a decision."
    )
    return results[best], False


def evaluate(
    tts_results: list[dict],
    blind_scores: dict[tuple[str, str], EntryScore],
    stt_results: list[dict],
    settings: BakeoffSettings,
) -> Decision:
    """blind_scores is keyed by (adapter, voice entry), as the bench results are."""
    reasons: list[str] = []
    tts, tts_ok = _pick_tts(tts_results, blind_scores, reasons)

    stt, stt_ok = None, False
    if not stt_results:
        reasons.append("STT not decided: no STT results yet.")
    else:
        fast = [r for r in stt_results if r["latency_p50_3s_s"] <= settings.stt_latency_max_s]
        stt = min(
            fast or stt_results,
            key=lambda r: (r["name_error_rate"], r["wer"], r["latency_p50_3s_s"]),
        )
        stt_ok = bool(fast)
        verdict = "passes" if fast else "no model passes"
        reasons.append(
            f"STT {stt['adapter']}: name error rate {stt['name_error_rate']:.3f}, p50 "
            f"{stt['latency_p50_3s_s']:.3f} s; {verdict} the "
            f"{settings.stt_latency_max_s} s latency gate."
        )
    return Decision(
        tts["adapter"] if tts else None,
        tts["voice_entry"] if tts else None,
        stt["adapter"] if stt else None,
        reasons,
        tts_ok and stt_ok,
        tts["llm_model"] if tts else None,
    )


def _table(header: list[str], rows: list[list]) -> list[str]:
    lines = [header, ["---"] * len(header), *rows]
    return ["| " + " | ".join(map(str, line)) + " |" for line in lines] + [""]


def render(
    decision: Decision,
    tts_results: list[dict],
    blind_scores: dict[tuple[str, str], EntryScore],
    anchors: dict | None,
    stt_results: list[dict],
    settings: BakeoffSettings,
    notes: str = "",
) -> str:
    done = blind_scores and stt_results
    lines = ["# M1 bake-off report" + ("" if done else " (PRELIMINARY)"), "", "## Decision", ""]
    lines += _table(
        ["TTS", "Voice entry", "LLM", "STT", "All gates passed"],
        [
            [
                decision.tts_adapter or "not decided",
                decision.voice_entry or "not decided",
                decision.llm_model or "not decided",
                decision.stt_adapter or "not decided",
                "yes" if decision.all_gates_passed else "no",
            ]
        ],
    )
    lines += [f"- {reason}" for reason in decision.reasons] + [""]

    lines += [
        "## TTS speed and memory",
        "",
        (
            f"Gates: TTFA p50 ≤ {settings.ttfa_max_s} s, RTF p95 ≤ {settings.rtf_max} while the LLM "
            f"generates, peak GPU memory ≤ {settings.vram_limit_mib} MiB, LLM fully on the GPU. "
            "A non-streaming adapter's TTFA is the time for the whole utterance."
        ),
        "",
    ]
    lines += _table(
        [
            "Run",
            "Adapter",
            "Entry",
            "LLM",
            "Streams",
            "TTFA p50/p95 s",
            "RTF p50/p95",
            "Peak MiB",
            "Headroom MiB",
            "Failed gates",
            "STT also busy: TTFA / RTF p95",
        ],
        [
            [
                r.get("run", "main"),
                r["adapter"],
                r["voice_entry"],
                f"{r['llm_model']} ({r['llm_tokens_per_s']} tok/s)",
                "yes" if r["streaming"] else "no",
                f"{r['ttfa_p50_s']:.3f} / {r['ttfa_p95_s']:.3f}",
                f"{r['rtf_p50']:.3f} / {r['rtf_p95']:.3f}",
                r["peak_used_mib"],
                settings.vram_limit_mib - r["peak_used_mib"],
                ", ".join(g for g, ok in r["gates"].items() if not ok) or "none",
                f"{r['all_generating']['ttfa_p50_s']:.3f} / {r['all_generating']['rtf_p95']:.3f}",
            ]
            for r in tts_results
        ],
    )
    lines += ["## Measured VRAM", ""]
    lines += [f"The card has {GPU_TOTAL_MIB} MiB. Headroom above is against the limit.", ""]
    lines += _table(
        ["Run folder", "Models", "Clean used MiB", "STT + TTS resident MiB", "All three, peak MiB"],
        [
            [
                r.get("run", "main"),
                f"{r['adapter']} {r['voice_entry']} + {r['llm_model']}",
                r["vram"]["clean_used_mib"],
                r["vram"]["stt_tts_resident_used_mib"],
                r["peak_used_mib"],
            ]
            for r in tts_results
        ],
    )

    lines += ["## Blind listening test", ""]
    if blind_scores:
        lines += _table(
            ["Adapter", "Entry", "Correct", "Same person", "Passed"],
            [
                [a, e, f"{s.correct}/{s.total}", f"{s.same_person_mean:.2f}", s.passed]
                for (a, e), s in blind_scores.items()
            ],
        )
        if anchors:
            lines += [
                (
                    f"Marked as a real human: real recordings {anchors['anchor_human_rate']}, "
                    f"synthetic {anchors['synthetic_human_rate']} (by entry: {anchors['by_entry']})."
                ),
                "",
            ]
    else:
        lines += ["Not done yet.", ""]

    lines += ["## STT", ""]
    if stt_results:
        lines += _table(
            ["Adapter", "Name error rate", "WER", "p50 latency, 3 s clip"],
            [
                [
                    r["adapter"],
                    f"{r['name_error_rate']:.3f}",
                    f"{r['wer']:.3f}",
                    f"{r['latency_p50_3s_s']:.3f} s",
                ]
                for r in stt_results
            ],
        )
    else:
        lines += ["Not done yet.", ""]

    lines += ["## Licences", ""]
    lines += _table(["Candidate", "Licence"], [list(item) for item in LICENCES.items()])
    if notes:
        lines += ["## Notes", "", notes.strip(), ""]
    return "\n".join(lines)


def _load_in_order(paths: list[Path]) -> list[dict]:
    return [json.loads(path.read_text(encoding="utf-8")) for path in paths]


def _load(paths: list[Path]) -> list[dict]:
    return _load_in_order(sorted(paths))


def load_runs(out: Path) -> list[dict]:
    """Every TTS result under out/, top level first, each tagged with the folder it is in."""
    paths = sorted(out.rglob("tts_*.json"), key=lambda p: (p.parent != out, p))
    return [
        result | {"run": "main" if path.parent == out else path.parent.name}
        for path, result in zip(paths, _load_in_order(paths), strict=True)
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=FILLED_MANIFEST)
    parser.add_argument("--notes", type=Path, default=Path("bakeoff/report_notes.md"))
    parser.add_argument("--out", type=Path, default=Path("bakeoff/report.md"))
    args = parser.parse_args()
    settings = BakeoffSettings(llm_model="unused")
    out = settings.out_dir
    # runs with the 8B LLM first, then the 4B fallback; other subfolders are only listed
    decisive = _load(list(out.glob("tts_*.json"))) + _load(list(out.glob("llm4b/tts_*.json")))
    every = load_runs(out)
    stt_results = _load(list(out.glob("stt_*.json")))

    blind_scores, anchors = {}, None
    responses_path = out / "blind" / "responses.json"
    if responses_path.exists():
        responses = json.loads(responses_path.read_text(encoding="utf-8"))
        key_json = json.loads((out / "blind" / "key.json").read_text(encoding="utf-8"))
        key = {clip_id: TrialKey(**value) for clip_id, value in key_json.items()}
        entries = {e.id: e for e in load_manifest(args.manifest).entries}
        for entry_id, result in score(responses, key).items():
            entry = entries[entry_id]
            voice = entry.voice_dir.name if entry.voice_dir else "builtin"
            blind_scores[(entry.adapter, voice)] = result
        anchors = anchor_report(responses, key)

    decision = evaluate(decisive, blind_scores, stt_results, settings)
    notes = args.notes.read_text(encoding="utf-8") if args.notes.exists() else ""
    text = render(decision, every, blind_scores, anchors, stt_results, settings, notes)
    args.out.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {args.out}")
