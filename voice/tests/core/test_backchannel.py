import pytest
from va_voice.core.backchannel import is_backchannel


@pytest.mark.parametrize("t", ["yeah", "Yeah.", "Mm-hm!", "uh huh", "right, right", "okay", "oh"])
def test_backchannels(t):
    assert is_backchannel(t)


@pytest.mark.parametrize("t", ["", "  ", "wait", "yeah but", "no", "wait I meant Friday",
                               "yeah yeah yeah yeah"])
def test_not_backchannels(t):
    assert not is_backchannel(t)
