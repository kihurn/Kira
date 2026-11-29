import pytest

from va_contracts.metrics import TurnMetrics
from va_contracts.session import TurnRecord


def test_user_turn_cannot_have_heard_text():
    with pytest.raises(ValueError):
        TurnRecord(turn_id=1, role="user", text="hi", heard_text="hi", t_start=0, t_end=1)


def test_wait_turn_metrics_optional():
    m = TurnMetrics(session_id="s", turn_id=1, user_speech_end=10.0, outcome="wait")
    assert m.first_audible is None and m.latency_first_audible() is None


def test_latency_first_audible():
    m = TurnMetrics(
        session_id="s", turn_id=1, user_speech_end=10.0, first_audible=10.85, outcome="reply"
    )
    assert m.latency_first_audible() == pytest.approx(0.85)
