"""Event orderings the plan's transition tables leave open."""

from va_voice.core.events import (
    CancelReply,
    CommitTurn,
    Duck,
    PhrasePlayed,
    ReplyFinished,
    ReplyStarted,
    SmartTurn,
    StartDraft,
    State,
    Tick,
    Transcript,
    Unduck,
    VadStart,
    VadStop,
)
from va_voice.core.floor import FloorController


def run(fc, *events):
    return [a for e in events for a in fc.handle(e)]


def speaking(q=False):
    fc = FloorController()
    fc.handle(ReplyStarted(10.0, reply_id=7, n_phrases=3, ends_with_question=q))
    return fc


def test_short_interruption_that_stopped_before_classification_is_drafted():
    fc = speaking()
    acts = run(fc, VadStart(11.0), VadStop(11.2), Transcript(11.4, 1, "stop"))
    assert acts == [Duck(), CancelReply(7), StartDraft(1, "stop")]
    assert fc.state == State.USER_PAUSED


def test_turn_end_heard_while_ducked_commits_on_cancel():
    fc = speaking()
    acts = run(fc, VadStart(11.0), VadStop(11.2), SmartTurn(11.25, done=True),
               Transcript(11.4, 1, "stop"))
    assert acts == [Duck(), CancelReply(7), CommitTurn(1, "stop")]
    assert fc.state == State.LISTENING


def test_backchannel_that_already_stopped_is_not_reviewed():
    fc = speaking()
    run(fc, VadStart(11.0), VadStop(11.2), Transcript(11.35, 1, "yeah"))
    assert fc.state == State.ASSISTANT_SPEAKING
    assert fc.handle(Transcript(11.9, 2, "yeah but no")) == []
    assert fc.latest_text == "yeah but no"
    # and that late text never becomes part of the next turn
    acts = run(fc, ReplyFinished(12.0, 7), VadStart(13.0), VadStop(13.5),
               SmartTurn(13.6, done=True))
    assert acts == []


def test_reply_ends_during_review_user_keeps_the_floor():
    fc = speaking()
    run(fc, VadStart(11.0), Transcript(11.35, 1, "yeah"))
    assert fc.handle(ReplyFinished(11.5, 7)) == []
    assert fc.state == State.USER_SPEAKING
    acts = run(fc, Transcript(12.0, 2, "yeah but no"), VadStop(12.2), SmartTurn(12.3, done=True))
    assert acts[-1] == CommitTurn(2, "yeah but no")


def test_reply_ends_after_timeout_resume_while_user_still_speaking():
    fc = speaking()
    run(fc, VadStart(11.0), Tick(11.9), ReplyFinished(12.0, 7))
    assert fc.state == State.USER_SPEAKING


def test_reply_ends_while_ducked_after_user_stopped():
    fc = speaking()
    acts = run(fc, VadStart(11.0), Transcript(11.1, 1, "okay"), VadStop(11.2),
               ReplyFinished(11.25, 7))
    assert acts == [Duck(), Unduck(), StartDraft(1, "okay")]
    assert fc.state == State.USER_PAUSED


def test_events_for_another_reply_are_ignored():
    fc = speaking(q=True)
    run(fc, PhrasePlayed(10.5, 6, 2), ReplyFinished(10.6, 6))
    assert fc.state == State.ASSISTANT_SPEAKING
    # the stale PhrasePlayed must not put reply 7 in answer position
    assert run(fc, VadStart(11.0), Transcript(11.4, 1, "yeah")) == [Duck(), Unduck()]


def test_resumed_overlap_text_never_leaks_into_next_turn():
    fc = speaking()
    acts = run(fc, VadStart(11.0), Transcript(11.35, 1, "yeah"), VadStop(11.6),
               Transcript(11.7, 2, "yeah"), ReplyFinished(12.0, 7),
               VadStart(13.0), VadStop(13.5), SmartTurn(13.6, done=True))
    assert acts == [Duck(), Unduck()]


def test_same_revision_is_drafted_once():
    fc = FloorController()
    acts = run(fc, VadStart(0), Transcript(0.2, 1, "so"), VadStop(0.5), VadStart(0.7), VadStop(0.9))
    assert acts == [StartDraft(1, "so")]


def test_turn_end_is_forgotten_if_user_resumes_while_ducked():
    fc = speaking()
    acts = run(fc, VadStart(11.0), VadStop(11.1), SmartTurn(11.12, done=True), VadStart(11.15),
               VadStop(11.2), Transcript(11.4, 1, "stop"))
    assert acts == [Duck(), CancelReply(7), StartDraft(1, "stop")]


def test_late_words_after_timeout_resume_still_cancel_while_user_speaks():
    fc = speaking()
    assert run(fc, VadStart(11.0), Tick(11.85)) == [Duck(), Unduck()]
    assert fc.handle(Transcript(12.0, 1, "wait I meant Friday")) == [CancelReply(7)]
    assert fc.state == State.USER_SPEAKING
