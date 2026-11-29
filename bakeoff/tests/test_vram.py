import time

import pytest

from va_bakeoff.vram import VramSampler


def test_peak_tracks_max():
    values = iter([1000, 5000, 3000])
    last = [3000]

    def reader():
        last[0] = next(values, last[0])
        return last[0], 12282 - last[0]

    with VramSampler(reader, poll_s=0.001) as sampler:
        deadline = time.monotonic() + 5
        while sampler.peak_used_mib < 5000 and time.monotonic() < deadline:
            time.sleep(0.001)

    assert sampler.start_used_mib == 1000
    assert sampler.start_free_mib == 11282
    assert sampler.peak_used_mib == 5000
    assert sampler.report() == {
        "start_used_mib": 1000,
        "start_free_mib": 11282,
        "peak_used_mib": 5000,
    }


def test_missing_nvml_raises_clear_error():
    def reader():
        raise ImportError("no module named pynvml")

    with pytest.raises(RuntimeError, match="NVML"), VramSampler(reader):
        pass


def test_reader_failure_during_sampling_is_not_silent():
    calls = [0]

    def reader():
        calls[0] += 1
        if calls[0] > 1:
            raise OSError("driver gone")
        return 1000, 11282

    with pytest.raises(RuntimeError, match="NVML"), VramSampler(reader, poll_s=0.001):
        time.sleep(0.05)
