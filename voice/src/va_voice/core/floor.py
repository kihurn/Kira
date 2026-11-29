"""The floor controller: owns every speak/wait/duck/yield decision (spec 6.3)."""

from dataclasses import dataclass

from va_voice.core.events import (
    Action,
    CommitTurn,
    DiscardDraftsOlderThan,
    Event,
    PlayCue,
    SmartTurn,
    StartDraft,
    State,
    Transcript,
    VadStart,
    VadStop,
)


@dataclass(frozen=True)
class FloorConfig:
    duck_window_s: float = 0.3
    resume_timeout_s: float = 0.8
    backchannel_max_words: int = 3
    cues_enabled: frozenset[str] = frozenset()


class FloorController:
    def __init__(self, config: FloorConfig = FloorConfig()) -> None:
        self._config = config
        self._state = State.LISTENING
        self._rev = -1
        self._text = ""
        self._draft_rev: int | None = None

    @property
    def state(self) -> State:
        return self._state

    @property
    def latest_text(self) -> str:
        return self._text

    def handle(self, event: Event) -> list[Action]:
        match event:
            case VadStart():
                return self._vad_start()
            case VadStop():
                return self._vad_stop()
            case Transcript(rev_id=rev_id, text=text):
                return self._transcript(rev_id, text)
            case SmartTurn(done=done):
                return self._smart_turn(done)
        return []

    def _vad_start(self) -> list[Action]:
        if self._state in (State.LISTENING, State.USER_PAUSED):
            if self._state is State.LISTENING:
                self._text = ""  # leftovers from a finished turn or a resumed backchannel
            self._state = State.USER_SPEAKING
        return []

    def _vad_stop(self) -> list[Action]:
        if self._state is not State.USER_SPEAKING:
            return []
        self._state = State.USER_PAUSED
        return self._start_draft()

    def _transcript(self, rev_id: int, text: str) -> list[Action]:
        if rev_id <= self._rev:
            return []
        self._rev, self._text = rev_id, text
        if self._draft_rev is None:
            return []
        self._draft_rev = None
        return [DiscardDraftsOlderThan(rev_id)]

    def _smart_turn(self, done: bool) -> list[Action]:
        if self._state is not State.USER_PAUSED:
            return []
        if not done:
            return [PlayCue("backchannel")] if "backchannel" in self._config.cues_enabled else []
        actions: list[Action] = []
        if self._text.strip():
            actions.append(CommitTurn(self._rev, self._text))
        self._state = State.LISTENING
        self._text = ""
        self._draft_rev = None  # a committed draft must never be discarded by later revisions
        return actions

    def _start_draft(self) -> list[Action]:
        if not self._text.strip() or self._draft_rev == self._rev:
            return []
        self._draft_rev = self._rev
        return [StartDraft(self._rev, self._text)]
