import numpy as np


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


class FakeTTS:
    """Yields each chunk after advancing the clock by its delay."""

    name = "fake"
    sample_rate = 1000

    def __init__(self, clock: FakeClock, script: list[tuple[float, np.ndarray]]):
        self.clock, self.script = clock, script

    def load(self) -> None: ...

    def unload(self) -> None: ...

    def synthesize_stream(self, text, voice_ref, style=None):
        for delay, chunk in self.script:
            self.clock.now += delay
            yield chunk
