"""Events in, actions out: the floor controller's whole interface.

`t` is seconds from a monotonic clock owned by the caller.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Literal


@dataclass(frozen=True)
class VadStart:
    t: float


@dataclass(frozen=True)
class VadStop:
    t: float


@dataclass(frozen=True)
class SmartTurn:
    t: float
    done: bool


@dataclass(frozen=True)
class Transcript:
    t: float
    rev_id: int
    text: str


@dataclass(frozen=True)
class UserNonSpeech:
    t: float
    kind: Literal["laugh", "cough"]


@dataclass(frozen=True)
class ReplyStarted:
    t: float
    reply_id: int
    n_phrases: int
    ends_with_question: bool


@dataclass(frozen=True)
class PhrasePlayed:
    t: float
    reply_id: int
    phrase_index: int


@dataclass(frozen=True)
class ReplyFinished:
    t: float
    reply_id: int


@dataclass(frozen=True)
class Tick:
    t: float


Event = (
    VadStart
    | VadStop
    | SmartTurn
    | Transcript
    | UserNonSpeech
    | ReplyStarted
    | PhrasePlayed
    | ReplyFinished
    | Tick
)


@dataclass(frozen=True)
class Duck:
    pass


@dataclass(frozen=True)
class Unduck:
    pass


@dataclass(frozen=True)
class CancelReply:
    reply_id: int


@dataclass(frozen=True)
class CommitTurn:
    rev_id: int
    text: str


@dataclass(frozen=True)
class StartDraft:
    rev_id: int
    text: str


@dataclass(frozen=True)
class DiscardDraftsOlderThan:
    rev_id: int


@dataclass(frozen=True)
class PlayCue:
    category: str


Action = (
    Duck | Unduck | CancelReply | CommitTurn | StartDraft | DiscardDraftsOlderThan | PlayCue
)


class State(Enum):
    LISTENING = "listening"
    USER_SPEAKING = "user_speaking"
    USER_PAUSED = "user_paused"
    ASSISTANT_SPEAKING = "assistant_speaking"
    ASSISTANT_DUCKED = "assistant_ducked"
