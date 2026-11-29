from va_bakeoff.blind.score import EntryScore
from va_bakeoff.config import BakeoffSettings
from va_bakeoff.report import evaluate, load_runs, render

SETTINGS = BakeoffSettings(llm_model="m:8b")


def tts(adapter="cb", entry="ex02", ttfa=0.3, failed=(), llm="m:8b"):
    gates = {g: g not in failed for g in ("ttfa", "rtf", "vram", "llm_on_gpu")}
    return {
        "adapter": adapter,
        "voice_entry": entry,
        "streaming": False,
        "llm_model": llm,
        "llm_tokens_per_s": 40.0,
        "ttfa_p50_s": ttfa,
        "ttfa_p95_s": ttfa,
        "rtf_p50": 0.2,
        "rtf_p95": 0.3,
        "peak_used_mib": 10000,
        "gates": gates,
        "passed": not failed,
        "all_generating": {"ttfa_p50_s": 1.0, "rtf_p95": 0.9, "peak_used_mib": 10000},
        "vram": {"clean_used_mib": 1000, "stt_tts_resident_used_mib": 5000},
    }


def blind(correct=8, same=4.5):
    return EntryScore(correct, 9, same, correct >= 7 and same >= 4.0)


def stt(adapter="whisper", ner=0.1, latency=0.2):
    return {"adapter": adapter, "name_error_rate": ner, "wer": 0.05, "latency_p50_3s_s": latency}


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


def test_tie_break_ttfa():
    decision = evaluate(
        [tts(entry="ex02", ttfa=0.4), tts(entry="ex04", ttfa=0.2)],
        {("cb", "ex02"): blind(8), ("cb", "ex04"): blind(8)},
        [stt()],
        SETTINGS,
    )

    assert decision.voice_entry == "ex04"


def test_no_pass_reports_failed_gates():
    decision = evaluate(
        [tts(entry="ex02", failed=("ttfa", "rtf")), tts(entry="ex04")],
        {("cb", "ex02"): blind(9), ("cb", "ex04"): blind(5)},
        [stt()],
        SETTINGS,
    )

    assert not decision.all_gates_passed
    # the best by blind score is named, with what it failed
    assert decision.voice_entry == "ex02"
    text = " ".join(decision.reasons)
    assert "No TTS entry passed" in text
    assert "ttfa" in text and "rtf" in text and "blind" in text


def test_missing_blind_test_picks_no_tts():
    decision = evaluate([tts()], {}, [stt()], SETTINGS)

    assert decision.tts_adapter is None and not decision.all_gates_passed
    assert "blind" in " ".join(decision.reasons)


def test_blind_entry_without_bench_result_is_reported():
    decision = evaluate([tts()], {("cb", "ex04"): blind()}, [stt()], SETTINGS)

    assert not decision.all_gates_passed
    assert "no bench result for cb/ex04" in " ".join(decision.reasons)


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
    assert "a finding" in text


def test_decision_may_use_the_smaller_llm():
    decision = evaluate(
        [tts(llm="m:8b", failed=("vram",)), tts(llm="m:4b")],
        {("cb", "ex02"): blind()},
        [stt()],
        SETTINGS,
    )

    assert decision.all_gates_passed and decision.llm_model == "m:4b"
    assert "m:4b" in " ".join(decision.reasons)


def test_first_listed_llm_wins_when_both_pass():
    decision = evaluate(
        [tts(llm="m:8b", ttfa=0.4), tts(llm="m:4b", ttfa=0.1)],
        {("cb", "ex02"): blind()},
        [stt()],
        SETTINGS,
    )

    assert decision.llm_model == "m:8b"


def test_when_nothing_passes_the_run_with_fewer_failures_is_reported():
    decision = evaluate(
        [tts(llm="m:8b", failed=("ttfa", "vram")), tts(llm="m:4b", failed=("ttfa",))],
        {("cb", "ex02"): blind()},
        [stt()],
        SETTINGS,
    )

    assert decision.llm_model == "m:4b" and not decision.all_gates_passed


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
