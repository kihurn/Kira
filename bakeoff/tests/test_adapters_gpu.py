import os

import numpy as np
import pytest
import soundfile as sf

from va_bakeoff.tts.chatterbox_adapter import ChatterboxTurboAdapter
from va_bakeoff.tts.kokoro_adapter import KokoroAdapter
from va_bakeoff.tts.voxcpm_adapter import VoxCPMAdapter
from va_bakeoff.tts.xtts_adapter import XttsAdapter

pytestmark = pytest.mark.gpu

PHRASE = "Oh, you did."


def synthesize(adapter, text, voice_ref=None) -> np.ndarray:
    chunks = list(adapter.synthesize_stream(text, voice_ref))
    assert all(c.dtype == np.float32 and c.ndim == 1 for c in chunks)
    return np.concatenate(chunks)


def assert_speech(wav: np.ndarray, sample_rate: int) -> None:
    assert np.abs(wav).max() > 1e-3
    assert np.count_nonzero(np.abs(wav) > 1e-3) > 0.5 * sample_rate


@pytest.fixture(scope="module")
def kokoro(clean_gpu):
    adapter = KokoroAdapter()
    adapter.load()
    yield adapter
    adapter.unload()


@pytest.fixture(scope="module")
def chatterbox(clean_gpu):
    adapter = ChatterboxTurboAdapter()
    adapter.load()
    yield adapter
    adapter.unload()


@pytest.fixture(scope="module")
def voxcpm(clean_gpu):
    adapter = VoxCPMAdapter()
    adapter.load()
    yield adapter
    adapter.unload()


def test_voxcpm_streams_a_cloned_voice(voxcpm, kokoro, tmp_path):
    words = "This is a calm reference recording. I am reading a few plain sentences, slowly."
    sf.write(tmp_path / "ref.wav", synthesize(kokoro, words), kokoro.sample_rate)
    (tmp_path / "ref.txt").write_text(words, encoding="utf-8")

    chunks = list(voxcpm.synthesize_stream("Oh, you did. That is wonderful news.", tmp_path))

    assert len(chunks) > 1, "not streaming"
    assert all(c.dtype == np.float32 and c.ndim == 1 for c in chunks)
    assert_speech(np.concatenate(chunks), voxcpm.sample_rate)


@pytest.mark.skipif(
    os.environ.get("COQUI_TOS_AGREED") != "1", reason="XTTS-v2 licence not accepted here"
)
def test_xtts_streams_a_cloned_voice(clean_gpu, kokoro, tmp_path):
    words = "This is a calm reference recording. I am reading a few plain sentences, slowly."
    sf.write(tmp_path / "ref.wav", synthesize(kokoro, words), kokoro.sample_rate)
    adapter = XttsAdapter()
    adapter.load()

    text = "Oh, you did. That is wonderful news, and I am very glad to hear it."
    chunks = list(adapter.synthesize_stream(text, tmp_path))
    adapter.unload()

    assert len(chunks) > 1, "not streaming"
    assert all(c.dtype == np.float32 and c.ndim == 1 for c in chunks)
    assert_speech(np.concatenate(chunks), adapter.sample_rate)


def test_kokoro_speaks(kokoro):
    assert_speech(synthesize(kokoro, PHRASE), kokoro.sample_rate)


def test_chatterbox_speaks_with_builtin_voice(chatterbox):
    assert_speech(synthesize(chatterbox, PHRASE), chatterbox.sample_rate)


def test_chatterbox_clones_from_voice_entry(chatterbox, kokoro, tmp_path):
    reference = (
        "This is a calm reference recording. I am reading a few plain sentences, slowly and "
        "evenly, so that the cloned voice has enough material to copy. Thank you for listening."
    )
    sf.write(tmp_path / "ref.wav", synthesize(kokoro, reference), kokoro.sample_rate)

    wav = synthesize(chatterbox, "[chuckle] " + PHRASE, tmp_path)

    assert_speech(wav, chatterbox.sample_rate)
