"""GPU memory sampling through NVML."""

import threading
from collections.abc import Callable
from typing import Self

Reader = Callable[[], tuple[int, int]]


def nvml_reader() -> tuple[int, int]:
    """(used_mib, free_mib) of GPU 0."""
    import pynvml

    pynvml.nvmlInit()
    try:
        # v2 leaves driver-reserved memory out of "used", matching nvidia-smi
        info = pynvml.nvmlDeviceGetMemoryInfo(
            pynvml.nvmlDeviceGetHandleByIndex(0), version=pynvml.nvmlMemory_v2
        )
        return info.used // 2**20, info.free // 2**20
    finally:
        pynvml.nvmlShutdown()


def read_vram(reader: Reader = nvml_reader) -> tuple[int, int]:
    try:
        return reader()
    except Exception as exc:
        raise RuntimeError(f"Cannot read GPU memory through NVML: {exc}") from exc


class VramSampler:
    """Tracks peak GPU memory used while the block runs."""

    def __init__(self, reader: Reader | None = None, poll_s: float = 0.1):
        self._reader = reader or nvml_reader
        self._poll_s = poll_s
        self._stop = threading.Event()
        self._error: RuntimeError | None = None
        self.start_used_mib = self.start_free_mib = self.peak_used_mib = 0

    def __enter__(self) -> Self:
        self.start_used_mib, self.start_free_mib = read_vram(self._reader)
        self.peak_used_mib = self.start_used_mib
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self._stop.set()
        self._thread.join()
        if self._error and exc_type is None:
            raise self._error

    def _run(self) -> None:
        try:
            while not self._stop.wait(self._poll_s):
                self.peak_used_mib = max(self.peak_used_mib, read_vram(self._reader)[0])
        except RuntimeError as err:
            self._error = err

    def report(self) -> dict:
        return {
            "start_used_mib": self.start_used_mib,
            "start_free_mib": self.start_free_mib,
            "peak_used_mib": self.peak_used_mib,
        }


def main() -> None:
    used, free = read_vram()
    print(f"used {used} MiB, free {free} MiB")
