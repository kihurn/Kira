"""The spec's replay acceptance test (section 9) at the logic level."""

from va_voice.core.events import (
    CancelReply,
    CommitTurn,
    Duck,
    PhrasePlayed,
    ReplyStarted,
    SmartTurn,
    State,
    Tick,
    Transcript,
    Unduck,
    VadStart,
    VadStop,
)
from va_voice.core.floor import FloorController
from va_voice.core.trim import trim_assistant_turn

PHRASES = [
    "It's on Thursday.",
    "The venue opens at eight.",
    "Bring a jacket.",
    "Parking is behind the hall.",
]


def test_backchannel_interruption_and_thinking_pause():
    fc = FloorController()

    def run(*events):
        return [a for e in events for a in fc.handle(e)]

    # 1. a quiet "yeah" at phrase 1 does not cancel
    acts = run(
        ReplyStarted(0.0, reply_id=1, n_phrases=4, ends_with_question=False),
        VadStart(0.5),
        Transcript(0.85, 1, "yeah"),
        VadStop(1.0),
        Tick(1.5),
    )
    assert acts == [Duck(), Unduck()]
    assert fc.state == State.ASSISTANT_SPEAKING

    # 2. a real interruption mid-phrase 3 cancels, and context keeps only what was heard
    acts = run(
        PhrasePlayed(2.0, 1, 0),
        PhrasePlayed(4.0, 1, 1),
        VadStart(5.0),
        Transcript(5.4, 2, "wait — I meant Friday"),
    )
    assert acts == [Duck(), CancelReply(1)]
    heard, interrupted = trim_assistant_turn(PHRASES, fully_played=2, partial_played=True)
    assert interrupted
    assert heard.endswith(" [interrupted]")
    assert PHRASES[3] not in heard

    # 3. a mid-thought pause in the user's utterance does not commit
    acts = run(VadStop(6.0), SmartTurn(6.1, done=False))
    assert not any(isinstance(a, CommitTurn) for a in acts)
    assert fc.state == State.USER_PAUSED
