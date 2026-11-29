import pytest

from va_bakeoff.tts.voxcpm_adapter import resolve_prompt


def voice(tmp_path, *names):
    for name in names:
        (tmp_path / f"{name}.wav").touch()
        (tmp_path / f"{name}.txt").write_text(f"words of {name}\n", encoding="utf-8")
    return tmp_path


def test_prompt_pairs_the_style_clip_with_its_transcript(tmp_path):
    folder = voice(tmp_path, "ref", "ref_happy")

    assert resolve_prompt(folder, "happy") == (folder / "ref_happy.wav", "words of ref_happy")
    assert resolve_prompt(folder, "sad") == (folder / "ref.wav", "words of ref")


def test_no_voice_entry_means_no_prompt():
    assert resolve_prompt(None, "happy") == (None, None)


def test_missing_transcript_is_an_error(tmp_path):
    (tmp_path / "ref.wav").touch()

    with pytest.raises(FileNotFoundError, match="ref.txt"):
        resolve_prompt(tmp_path, None)
