import pytest

from va_bakeoff.tts.xtts_adapter import XttsAdapter


def test_xtts_needs_a_voice_entry():
    with pytest.raises(ValueError, match="voice entry"):
        next(XttsAdapter().synthesize_stream("Hi.", None))
