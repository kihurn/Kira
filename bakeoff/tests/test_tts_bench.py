import json
import time

import numpy as np
import pytest
from fakes import FakeClock, FakeTTS

from va_bakeoff.config import BakeoffSettings
from va_bakeoff.measure import TTSMeasurement
from va_bakeoff.tts.chatterbox_adapter import resolve_ref
from va_bakeoff.tts_bench import PHRASES, abort_after, run_phrases, summarize, write_result

SETTINGS = BakeoffSettings(llm_model="m:8b")


def measurements(ttfa, rtf):
    return [TTSMeasurement(t, 1.0, r, r) for t, r in zip(ttfa, rtf, strict=True)]


def test_summary_percentiles_and_passing_gates():
    result = summarize(
        measurements([0.1, 0.2, 0.3], [0.2, 0.2, 0.4]),
        peak_used_mib=11000,
        llm_gpu_fraction=1.0,
        settings=SETTINGS,
    )

    assert result["ttfa_p50_s"] == pytest.approx(0.2)
    assert result["ttfa_p95_s"] == pytest.approx(0.29)
    assert result["rtf_p95"] == pytest.approx(0.38)
    assert result["gates"] == {"ttfa": True, "rtf": True, "vram": True, "llm_on_gpu": True}
    assert result["passed"] is True


@pytest.mark.parametrize(
    ("ttfa", "rtf", "peak", "fraction", "failed"),
    [
        (0.6, 0.2, 9000, 1.0, "ttfa"),
        (0.1, 0.7, 9000, 1.0, "rtf"),
        (0.1, 0.2, 11265, 1.0, "vram"),
        (0.1, 0.2, 9000, 0.8, "llm_on_gpu"),
    ],
)
def test_summary_names_the_failed_gate(ttfa, rtf, peak, fraction, failed):
    result = summarize(measurements([ttfa], [rtf]), peak, fraction, SETTINGS)

    assert [gate for gate, ok in result["gates"].items() if not ok] == [failed]
    assert result["passed"] is False


def test_run_phrases_cycles_phrases():
    clock = FakeClock()
    adapter = FakeTTS(clock, [(0.1, np.full(100, 0.5, dtype=np.float32))])

    results = run_phrases(adapter, None, runs=len(PHRASES) + 2, clock=clock)

    assert len(results) == len(PHRASES) + 2


def test_write_result_name(tmp_path):
    path = write_result(tmp_path / "out", "kokoro", "builtin", {"passed": True})

    assert path.name == "tts_kokoro_builtin.json"
    assert json.loads(path.read_text()) == {"passed": True}


def test_resolve_ref_prefers_style_clip_and_falls_back(tmp_path):
    (tmp_path / "ref.wav").touch()
    (tmp_path / "ref_happy.wav").touch()

    assert resolve_ref(tmp_path, "happy") == tmp_path / "ref_happy.wav"
    assert resolve_ref(tmp_path, "sad") == tmp_path / "ref.wav"
    assert resolve_ref(tmp_path, None) == tmp_path / "ref.wav"
    assert resolve_ref(None, "happy") is None


def test_resolve_ref_missing_clip_is_an_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="ref.wav"):
        resolve_ref(tmp_path, None)


def test_abort_after_fires_only_when_the_block_overruns():
    fired = []

    with abort_after(5.0, lambda: fired.append("early")):
        pass
    with abort_after(0.01, lambda: fired.append("late")):
        time.sleep(0.2)

    assert fired == ["late"]
