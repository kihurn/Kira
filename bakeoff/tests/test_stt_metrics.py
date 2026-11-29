import pytest

from va_bakeoff.stt.metrics import name_error_rate, word_error_rate

NAMES = ["Cheras", "Jalan Jasmin", "Subang"]


def test_name_match_ignores_case_and_punct():
    assert name_error_rate(["I live in Cheras."], ["i live in cheras,"], NAMES) == 0.0


def test_multiword_name():
    ref = ["Meet me at Jalan Jasmin."]

    assert name_error_rate(ref, ["meet me at jalan, jasmin"], NAMES) == 0.0
    assert name_error_rate(ref, ["meet me at jasmin jalan"], NAMES) == 1.0


def test_missed_name_counts():
    refs = ["From Cheras to Subang.", "Cheras again, Cheras."]
    hyps = ["from cheras to subangs", "cheras again"]

    # Subang misheard, and one of the two repeats of Cheras is missing
    assert name_error_rate(refs, hyps, NAMES) == pytest.approx(2 / 4)


def test_no_names_in_references_is_an_error():
    with pytest.raises(ValueError, match="no name"):
        name_error_rate(["hello"], ["hello"], NAMES)


def test_word_error_rate_ignores_case_and_punct():
    assert word_error_rate(["Yes, it's here."], ["yes its here"]) == 0.0
    assert word_error_rate(["one two"], ["one three"]) == 0.5


def test_possessive_still_counts_as_the_name():
    refs = ["Arjun's flight lands soon."]

    assert name_error_rate(refs, ["arjun’s flight lands soon"], ["Arjun"]) == 0.0
    assert name_error_rate(refs, ["are june's flight lands soon"], ["Arjun"]) == 1.0
