import time
from pathlib import Path


class WhisperAdapter:
    def __init__(self, model: str = "large-v3-turbo", compute_type: str = "int8_float16"):
        self.model = model
        self.compute_type = compute_type
        self.name = f"whisper-{model}-{compute_type}"
        self._model = None

    def load(self) -> None:
        # torch ships the CUDA DLLs ctranslate2 needs; importing it first puts them on the path
        import torch  # noqa: F401
        from faster_whisper import WhisperModel

        self._model = WhisperModel(self.model, device="cuda", compute_type=self.compute_type)

    def transcribe(self, wav: Path, hints: list[str]) -> tuple[str, float]:
        start = time.perf_counter()
        segments, _ = self._model.transcribe(
            str(wav),
            language="en",
            initial_prompt=", ".join(hints) or None,
            condition_on_previous_text=False,
        )
        text = " ".join(segment.text.strip() for segment in segments)  # decoding happens here
        return text, time.perf_counter() - start
