import pytest

from va_bakeoff.blind.score import EntryScore
from va_bakeoff.config import BakeoffSettings
from va_bakeoff.report import evaluate, live_gates, load_runs, render

SETTINGS = BakeoffSettings(llm_model="m:8b")


def tts(adapter="cb", entry="ex02", ttfa=0.3, rtf=0.3, peak=10000, llm="m:8b", on_gpu=1.0):
    gates = {
        "ttfa": ttfa <= 0.5,
        "rtf": rtf <= 0.5,
        "vram": peak <= 11264,
        "llm_on_gpu": on_gpu >= 0.999,
    }
    return {
        "adapter": adapter,
        "voice_entry": entry,
        "streaming": False,
        "llm_model": llm,
        "llm_tokens_per_s": 40.0,
        "llm_gpu_fraction": on_gpu,
        "ttfa_p50_s": ttfa,
        "ttfa_p95_s": ttfa,
        "rtf_p50": rtf,
        "rtf_p95": rtf,
        "peak_used_mib": peak,
        "gates": gates,
        "passed": all(gates.values()),
        "all_generating": {"ttfa_p50_s": 1.0, "rtf_p95": 0.9, "peak_used_mib": peak},
        "vram": {"clean_used_mib": 1000, "stt_tts_resident_used_mib": 5000},
    }


def blind(correct=8, same=4.5):
    return EntryScore(correct, 9, same, correct >= 7 and same >= 4.0)


def stt(adapter="whisper", ner=0.1, latency=0.2):
    return {"adapter": adapter, "name_error_rate": ner, "wer": 0.05, "latency_p50_3s_s": latency}


@pytest.mark.parametrize(
    ("changes", "failed"),
    [
        ({"ttfa": 1.1, "rtf": 0.99}, []),
        ({"ttfa": 1.11}, ["ttfa"]),
        ({"rtf": 1.0}, ["rtf"]),
        ({"peak": 11265}, ["vram"]),
        ({"on_gpu": 0.9}, ["llm_on_gpu"]),
    ],
)
def test_live_gates(changes, failed):
    gates = live_gates(tts(**changes), SETTINGS)

    assert [name for name, ok in gates.items() if not ok] == failed


def test_picks_passing_entry_with_best_blind_score():
    decision = evaluate(
        [tts(entry="ex02", ttfa=0.1), tts(entry="ex04", ttfa=0.4)],
        {("cb", "ex02"): blind(7), ("cb", "ex04"): blind(9)},
        [stt()],
        SETTINGS,
    )

    assert (decision.tts_adapter, decision.voice_entry) == ("cb", "ex04")
    assert decision.stt_adapter == "whisper"
    assert decision.all_gates_passed


def test_blind_winner_only_needs_to_be_live_viable():
    decision = evaluate(
        [tts("fast", ttfa=0.1), tts("natural", ttfa=1.0, rtf=0.6)],
        {("fast", "ex02"): blind(7), ("natural", "ex02"): blind(9)},
        [stt()],
        SETTINGS,
    )

    assert decision.tts_adapter == "natural" and decision.all_gates_passed
    assert "misses preferred: ttfa, rtf" in " ".join(decision.reasons)


def test_tie_break_ttfa():
    decision = evaluate(
        [tts(entry="ex02", ttfa=0.4), tts(entry="ex04", ttfa=0.2)],
        {("cb", "ex02"): blind(8), ("cb", "ex04"): blind(8)},
        [stt()],
        SETTINGS,
    )

    assert decision.voice_entry == "ex04"


def test_a_candidate_that_is_not_live_viable_never_wins_over_one_that_is():
    decision = evaluate(
        [tts("stutters", rtf=1.4), tts("viable")],
        {("stutters", "ex02"): blind(9), ("viable", "ex02"): blind(7)},
        [stt()],
        SETTINGS,
    )

    assert decision.tts_adapter == "viable" and decision.all_gates_passed


def test_live_viable_but_failing_the_blind_test_is_flagged():
    decision = evaluate([tts()], {("cb", "ex02"): blind(5)}, [stt()], SETTINGS)

    assert decision.voice_entry == "ex02" and not decision.all_gates_passed
    assert "blind" in " ".join(decision.reasons)


def test_nothing_live_viable_reports_failed_gates():
    decision = evaluate(
        [tts(entry="ex02", ttfa=2.0, rtf=1.2)], {("cb", "ex02"): blind(5)}, [stt()], SETTINGS
    )

    assert not decision.all_gates_passed and decision.voice_entry == "ex02"
    text = " ".join(decision.reasons)
    assert "No TTS entry" in text
    assert "ttfa" in text and "rtf" in text and "blind" in text


def test_missing_blind_test_picks_no_tts():
    decision = evaluate([tts()], {}, [stt()], SETTINGS)

    assert decision.tts_adapter is None and not decision.all_gates_passed
    assert "blind" in " ".join(decision.reasons)


def test_blind_entry_without_bench_result_is_reported():
    decision = evaluate([tts()], {("cb", "ex04"): blind()}, [stt()], SETTINGS)

    assert not decision.all_gates_passed
    assert "no bench result for cb/ex04" in " ".join(decision.reasons)


def test_decision_may_use_the_smaller_llm():
    decision = evaluate(
        [tts(llm="m:8b", peak=11800), tts(llm="m:4b")],
        {("cb", "ex02"): blind()},
        [stt()],
        SETTINGS,
    )

    assert decision.all_gates_passed and decision.llm_model == "m:4b"
    assert "m:4b" in " ".join(decision.reasons)


def test_first_listed_llm_wins_when_both_are_live_viable():
    decision = evaluate(
        [tts(llm="m:8b", ttfa=0.9), tts(llm="m:4b", ttfa=0.1)],
        {("cb", "ex02"): blind()},
        [stt()],
        SETTINGS,
    )

    assert decision.llm_model == "m:8b"


def test_when_nothing_is_viable_the_run_with_fewer_failures_is_reported():
    decision = evaluate(
        [tts(llm="m:8b", ttfa=2.0, peak=11800), tts(llm="m:4b", ttfa=2.0)],
        {("cb", "ex02"): blind()},
        [stt()],
        SETTINGS,
    )

    assert decision.llm_model == "m:4b" and not decision.all_gates_passed


def test_stt_latency_gate_excludes_slow_model():
    decision = evaluate(
        [tts()],
        {("cb", "ex02"): blind()},
        [stt("slow", ner=0.0, latency=0.5), stt("fast", ner=0.2)],
        SETTINGS,
    )

    assert decision.stt_adapter == "fast"


def test_no_stt_within_latency_is_flagged():
    decision = evaluate([tts()], {("cb", "ex02"): blind()}, [stt("slow", latency=0.5)], SETTINGS)

    assert decision.stt_adapter == "slow" and not decision.all_gates_passed
    assert "latency" in " ".join(decision.reasons)


def test_report_marks_missing_parts_and_shows_headroom():
    decision = evaluate([tts()], {}, [], SETTINGS)

    text = render(decision, [tts()], {}, None, [], SETTINGS, notes="a finding")

    assert "PRELIMINARY" in text
    assert "1264" in text  # 11264 limit - 10000 peak
    assert "Apache-2.0" in text and "CC BY-NC 4.0" in text
    assert "Coqui Public Model License" in text
    assert "a finding" in text


def test_report_shows_which_runs_are_live_viable():
    text = render(
        evaluate([tts()], {}, [], SETTINGS),
        [tts("ok", ttfa=0.9, rtf=0.6), tts("slow", rtf=1.4)],
        {},
        None,
        [],
        SETTINGS,
    )

    rows = {line.split("|")[2].strip(): line for line in text.splitlines() if "| main |" in line}
    assert "| yes | ttfa, rtf |" in rows["ok"]
    assert "| no: rtf | rtf |" in rows["slow"]


def test_load_runs_marks_which_folder_each_result_came_from(tmp_path):
    (tmp_path / "llm4b").mkdir()
    (tmp_path / "tts_a_e.json").write_text("{}")
    (tmp_path / "llm4b" / "tts_a_e.json").write_text("{}")

    runs = load_runs(tmp_path)

    assert [r["run"] for r in runs] == ["main", "llm4b"]


def test_report_shows_the_run_folder():
    result = tts() | {"run": "vox_steps10"}

    text = render(evaluate([tts()], {}, [], SETTINGS), [result], {}, None, [], SETTINGS)

    assert text.count("vox_steps10") == 2  # speed table and memory table
