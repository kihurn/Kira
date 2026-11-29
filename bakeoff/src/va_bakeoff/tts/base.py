from collections.abc import Iterator
from pathlib import Path
from typing import Protocol

import numpy as np


class TTSAdapter(Protocol):
    name: str
    sample_rate: int

    def load(self) -> None: ...

    def unload(self) -> None: ...

    def synthesize_stream(
        self, text: str, voice_ref: Path | None, style: str | None = None
    ) -> Iterator[np.ndarray]:
        """Float32 mono chunks at sample_rate."""
        ...
