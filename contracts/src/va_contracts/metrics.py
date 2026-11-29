"""One record per turn, written as a JSON line to ``sessions/<session_id>/metrics.jsonl``."""

from typing import Literal

from pydantic import BaseModel


class TurnMetrics(BaseModel):
    """Times are seconds from a monotonic clock. None means the event never happened."""

    session_id: str
    turn_id: int
    user_speech_end: float
    turn_committed: float | None = None
    first_llm_token: float | None = None
    first_audible: float | None = None
    first_useful_words: float | None = None
    barge_in_onset: float | None = None
    barge_in_ducked: float | None = None
    barge_in_silent: float | None = None
    playback_underruns: int = 0
    peak_vram_mib: int | None = None
    outcome: Literal["reply", "wait", "cancelled", "backchannel_resumed"]

    def latency_first_audible(self) -> float | None:
        if self.first_audible is None:
            return None
        return self.first_audible - self.user_speech_end
