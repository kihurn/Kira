from pathlib import Path
from typing import Protocol


class STTAdapter(Protocol):
    name: str

    def load(self) -> None: ...

    def transcribe(self, wav: Path, hints: list[str]) -> tuple[str, float]:
        """(text, latency in seconds)."""
        ...
