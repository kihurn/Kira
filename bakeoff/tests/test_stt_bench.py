import numpy as np
import pytest
import soundfile as sf

from va_bakeoff.stt.bench import bench
from va_bakeoff.stt.record import (
    SENTENCE_FILE,
    Sentence,
    input_rate,
    load_sentences,
    record_all,
    sentence_file,
)

SENTENCES = [
    Sentence("I live in Cheras.", ["Cheras"]),
    Sentence("Drive to Subang now.", ["Subang"]),
]


class FakeSTT:
    name = "fake"

    def __init__(self):
        self.calls = []

    def load(self): ...

    def transcribe(self, wav, hints):
        info = sf.info(wav)
        self.calls.append((info.frames / info.samplerate, hints))
        text = "i live in cheras" if wav.stem.startswith("1") else "drive to super now"
        return text, 0.1 * len(self.calls)


def test_bench_scores_recordings_and_times_three_second_clips(tmp_path):
    for n, seconds in [(1, 5.0), (2, 1.0)]:
        sf.write(tmp_path / f"{n}.wav", np.zeros(int(seconds * 16000)), 16000)
    adapter = FakeSTT()

    result = bench(adapter, SENTENCES, tmp_path)

    assert result["name_error_rate"] == 0.5
    assert result["wer"] == pytest.approx(1 / 8)
    # warm-up, then for each sentence the whole clip and a 3 s clip
    assert [round(s, 1) for s, _ in adapter.calls] == [3.0, 5.0, 3.0, 1.0, 3.0]
    assert result["latency_p50_3s_s"] == pytest.approx(0.4)
    assert adapter.calls[1][1] == ["Cheras", "Subang"]


def test_bench_names_missing_recordings(tmp_path):
    with pytest.raises(FileNotFoundError, match="1, 2"):
        bench(FakeSTT(), SENTENCES, tmp_path)


def test_record_all_resumes(tmp_path):
    sf.write(tmp_path / "1.wav", np.zeros(100), 16000)
    prompts = []

    def record():
        return np.full(16000, 0.1, dtype=np.float32)

    record_all(SENTENCES, tmp_path, record, prompts.append)

    assert len(prompts) == 1 and "Subang" in prompts[0]
    assert sf.info(tmp_path / "1.wav").frames == 100
    assert sf.info(tmp_path / "2.wav").frames == 16000


def test_record_all_retries_a_silent_take(tmp_path):
    takes = iter([np.zeros(16000, dtype=np.float32), np.full(16000, 0.1, dtype=np.float32)])

    record_all(SENTENCES[:1], tmp_path, lambda: next(takes), lambda prompt: "")

    assert sf.read(tmp_path / "1.wav")[0].max() > 0.05


def test_sentence_file_names_appear_in_their_sentences():
    from va_bakeoff.stt.metrics import tokens

    sentences = load_sentences(SENTENCE_FILE)

    assert len(sentences) >= 30
    for sentence in sentences:
        assert sentence.names, sentence.text
        for name in sentence.names:
            assert " ".join(tokens(name)) in " ".join(tokens(sentence.text))


def test_record_all_saves_at_the_microphone_rate(tmp_path):
    def record():
        return np.full(44100, 0.1, dtype=np.float32)

    record_all(SENTENCES[:1], tmp_path, record, lambda prompt: "", rate=44100)

    assert sf.info(tmp_path / "1.wav").samplerate == 44100


def test_input_rate_falls_back_to_the_device_rate():
    class Refuses16k:
        class PortAudioError(Exception): ...

        def check_input_settings(self, **settings):
            raise self.PortAudioError("Invalid sample rate")

        def query_devices(self, device, kind):
            return {"default_samplerate": 44100.0}

    class Accepts(Refuses16k):
        def check_input_settings(self, **settings): ...

    assert input_rate(Refuses16k(), 23) == 44100
    assert input_rate(Accepts(), 1) == 16000


def test_a_local_sentence_file_replaces_the_seeded_one(tmp_path):
    local = tmp_path / "stt_sentences.yaml"
    assert sentence_file(local) == SENTENCE_FILE

    local.write_text('- {text: "Hi Sam.", names: [Sam]}', encoding="utf-8")

    assert sentence_file(local) == local


def test_a_misspelled_name_is_reported_before_recording(tmp_path):
    path = tmp_path / "stt_sentences.yaml"
    path.write_text(
        '- {text: "Hi Sam.", names: [Sam]}\n- {text: "Off to Subang.", names: [Subng]}\n',
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="sentence 2.*Subng"):
        load_sentences(path)
