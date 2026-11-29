import numpy as np
import pytest
from fakes import FakeClock, FakeTTS

from va_bakeoff.measure import measure_tts


def audio(seconds: float, level: float = 0.5) -> np.ndarray:
    return np.full(int(seconds * 1000), level, dtype=np.float32)


def test_ttfa_skips_silent_chunks():
    clock = FakeClock()
    adapter = FakeTTS(
        clock,
        [
            (0.1, np.zeros(0, dtype=np.float32)),
            (0.1, audio(0.5, 0.0)),
            (0.1, audio(0.5, 0.0005)),
            (0.2, audio(0.5)),
        ],
    )

    result, wav = measure_tts(adapter, "hi", None, clock=clock)

    assert result.ttfa_s == pytest.approx(0.5)
    assert wav.dtype == np.float32
    assert len(wav) == 1500


def test_rtf_computation():
    clock = FakeClock()
    adapter = FakeTTS(clock, [(0.25, audio(1.0)), (0.25, audio(1.0))])

    result, _ = measure_tts(adapter, "hi", None, clock=clock)

    assert result.audio_s == pytest.approx(2.0)
    assert result.wall_s == pytest.approx(0.5)
    assert result.rtf == pytest.approx(0.25)


def test_silence_only_output_is_an_error():
    clock = FakeClock()
    adapter = FakeTTS(clock, [(0.1, audio(0.5, 0.0))])

    with pytest.raises(RuntimeError, match="no audible audio"):
        measure_tts(adapter, "hi", None, clock=clock)
