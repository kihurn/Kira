"""The floor controller: owns every speak/wait/duck/yield decision (spec 6.3)."""

from dataclasses import dataclass

from va_voice.core.backchannel import is_backchannel
from va_voice.core.events import (
    Action,
    CancelReply,
    CommitTurn,
    DiscardDraftsOlderThan,
    Duck,
    Event,
    PhrasePlayed,
    PlayCue,
    ReplyFinished,
    ReplyStarted,
    SmartTurn,
    StartDraft,
    State,
    Tick,
    Transcript,
    Unduck,
    UserNonSpeech,
    VadStart,
    VadStop,
)


@dataclass(frozen=True)
class FloorConfig:
    duck_window_s: float = 0.3
    resume_timeout_s: float = 0.8
    review_grace_s: float = 0.6  # STT finals land after VadStop
    backchannel_max_words: int = 3
    cues_enabled: frozenset[str] = frozenset()


def _has_words(text: str) -> bool:
    """Punctuation alone ("...", "?") counts as blank."""
    return any(c.isalnum() for c in text)


class FloorController:
    def __init__(self, config: FloorConfig = FloorConfig()) -> None:
        self._config = config
        self._state = State.LISTENING
        self._rev = -1
        self._text = ""
        self._draft_rev: int | None = None
        self._vad_active = False
        self._stop_t = float("-inf")  # last VadStop
        # current reply
        self._reply_id: int | None = None
        self._n_phrases = 0
        self._ends_with_question = False
        self._played = 0
        # current overlap
        self._onset = 0.0
        self._turn_done = False  # Smart Turn said done before the user got the floor
        self._reviewing = False  # resumed, but later words may still cancel

    @property
    def state(self) -> State:
        return self._state

    @property
    def latest_text(self) -> str:
        return self._text

    def handle(self, event: Event) -> list[Action]:
        match event:
            case VadStart(t=t):
                self._vad_active = True
                self._turn_done = False
                return self._vad_start(t)
            case VadStop(t=t):
                self._vad_active = False
                self._stop_t = t
                return self._vad_stop()
            case Transcript(t=t, rev_id=rev_id, text=text):
                return self._transcript(t, rev_id, text)
            case SmartTurn(done=done):
                return self._smart_turn(done)
            case Tick(t=t) if self._state is State.ASSISTANT_DUCKED:
                return self._classify_overlap(t)
            case Tick(t=t) if self._reviewing:
                self._expire_review(t)
            case UserNonSpeech() if self._state is State.ASSISTANT_DUCKED:
                return self._resume()
            case ReplyStarted():
                return self._reply_started(event)
            case PhrasePlayed(t=t, reply_id=reply_id, phrase_index=index) if (
                reply_id == self._reply_id
            ):
                return self._phrase_played(t, index)
            case ReplyFinished(reply_id=reply_id) if reply_id == self._reply_id:
                return self._reply_finished()
        return []

    def _reply_started(self, reply: ReplyStarted) -> list[Action]:
        user_turn = self._state in (State.USER_SPEAKING, State.USER_PAUSED)
        if user_turn and _has_words(self._text):
            return [CancelReply(reply.reply_id)]  # stale: the user has moved on
        self._reply_id = reply.reply_id
        self._n_phrases = reply.n_phrases
        self._ends_with_question = reply.ends_with_question
        self._played = 0
        self._reviewing = False
        if self._state is State.ASSISTANT_DUCKED:
            self._onset = reply.t  # the client stays ducked
            return []
        if self._vad_active or self._state is State.USER_PAUSED:
            # No words yet: an overlap until they arrive. A pending turn end carries over.
            self._onset = reply.t
            self._state = State.ASSISTANT_DUCKED
            return [Duck()]
        self._state = State.ASSISTANT_SPEAKING
        return []

    def _phrase_played(self, t: float, index: int) -> list[Action]:
        self._played = index + 1
        if self._reviewing and not self._expire_review(t) and self._review_cancels():
            return self._cancel_reply()
        return []

    def _vad_start(self, t: float) -> list[Action]:
        if self._state is State.ASSISTANT_SPEAKING:
            self._onset = t
            self._text = ""  # from here on, any text belongs to the overlap
            self._reviewing = False
            self._state = State.ASSISTANT_DUCKED
            return [Duck()]
        if self._state in (State.LISTENING, State.USER_PAUSED):
            if self._state is State.LISTENING:
                self._text = ""  # leftovers from a finished turn or a resumed overlap
            self._state = State.USER_SPEAKING
        return []

    def _vad_stop(self) -> list[Action]:
        if self._state is State.ASSISTANT_SPEAKING and not self._reviewing:
            self._text = ""  # a resumed overlap is never committed
        if self._state is not State.USER_SPEAKING:
            return []
        self._state = State.USER_PAUSED
        return self._start_draft()

    def _transcript(self, t: float, rev_id: int, text: str) -> list[Action]:
        if rev_id <= self._rev:
            return []
        self._rev = rev_id
        if self._reviewing and self._expire_review(t):
            return []
        self._text = text
        actions: list[Action] = []
        redraft = self._state is State.USER_PAUSED and _has_words(text)
        if self._draft_rev is not None or (redraft and not self._turn_done):
            self._draft_rev = None
            actions.append(DiscardDraftsOlderThan(rev_id))
        if self._state is State.ASSISTANT_DUCKED:
            actions += self._classify_overlap(t)
        elif self._reviewing and self._review_cancels():
            actions += self._cancel_reply()
        elif redraft:
            actions += self._end_turn() if self._turn_done else self._start_draft()
        return actions

    def _smart_turn(self, done: bool) -> list[Action]:
        overlap_open = self._state is State.ASSISTANT_DUCKED or self._reviewing
        if overlap_open and not self._vad_active:
            self._turn_done = done
        if self._state is not State.USER_PAUSED:
            return []
        self._turn_done = done
        if not done:
            return [PlayCue("backchannel")] if "backchannel" in self._config.cues_enabled else []
        return self._end_turn()

    def _end_turn(self) -> list[Action]:
        if not _has_words(self._text):
            self._turn_done = True  # commit when the transcript arrives
            return []
        commit = CommitTurn(self._rev, self._text)
        self._state = State.LISTENING
        self._text = ""
        self._turn_done = False
        self._draft_rev = None  # a committed draft must never be discarded by later revisions
        return [commit]

    def _start_draft(self) -> list[Action]:
        if not _has_words(self._text) or self._draft_rev == self._rev:
            return []
        self._draft_rev = self._rev
        return [StartDraft(self._rev, self._text)]

    def _is_backchannel(self) -> bool:
        return is_backchannel(self._text, self._config.backchannel_max_words)

    def _classify_overlap(self, t: float) -> list[Action]:
        elapsed = t - self._onset
        if elapsed < self._config.duck_window_s:
            return []
        if self._is_backchannel() and not self._answer_position():
            self._reviewing = self._review_open(t)
            if not self._reviewing:
                self._text = ""
            return self._resume()
        if _has_words(self._text):
            return self._cancel_reply()
        if elapsed >= self._config.resume_timeout_s:
            self._reviewing = self._review_open(t)  # slow STT may still deliver words
            return self._resume()
        return []

    def _answer_position(self) -> bool:
        """Even "yeah" is a turn once the reply has asked its question or ended (spec 6.3)."""
        asking = self._ends_with_question and self._played >= self._n_phrases - 1
        return asking or self._played >= self._n_phrases

    def _review_cancels(self) -> bool:
        if not _has_words(self._text):
            return False
        return self._answer_position() or not self._is_backchannel()

    def _review_open(self, t: float) -> bool:
        return self._vad_active or t < self._stop_t + self._config.review_grace_s

    def _expire_review(self, t: float) -> bool:
        if self._review_open(t):
            return False
        self._reviewing = False
        self._turn_done = False
        self._text = ""
        return True

    def _resume(self) -> list[Action]:
        self._state = State.ASSISTANT_SPEAKING
        return [Unduck()]

    def _cancel_reply(self) -> list[Action]:
        self._reviewing = False
        return [CancelReply(self._reply_id), *self._give_user_floor()]

    def _give_user_floor(self) -> list[Action]:
        """Hand over to the user, who may already have stopped (or finished) talking."""
        if self._vad_active:
            self._state = State.USER_SPEAKING
            return []
        self._state = State.USER_PAUSED
        return self._end_turn() if self._turn_done else self._start_draft()

    def _reply_finished(self) -> list[Action]:
        self._reviewing = False
        if self._state is State.ASSISTANT_DUCKED:
            return [Unduck(), *self._give_user_floor()]
        if self._state is State.ASSISTANT_SPEAKING:
            if self._vad_active:
                return self._give_user_floor()
            self._state = State.LISTENING
        return []
