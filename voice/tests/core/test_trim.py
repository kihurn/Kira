from va_voice.core.trim import trim_assistant_turn

P = ["It's on Thursday.", "The venue opens at eight.", "Bring a jacket."]

def test_fully_heard():
    assert trim_assistant_turn(P, 3, False) == (" ".join(P), False)

def test_cut_between_phrases():
    assert trim_assistant_turn(P, 1, False) == ("It's on Thursday.", True)

def test_cut_mid_phrase():
    assert trim_assistant_turn(P, 1, True) == (
        "It's on Thursday. The venue opens at eight. [interrupted]", True)

def test_cut_before_anything():
    assert trim_assistant_turn(P, 0, True) == ("It's on Thursday. [interrupted]", True)
    assert trim_assistant_turn(P, 0, False) == ("", True)
