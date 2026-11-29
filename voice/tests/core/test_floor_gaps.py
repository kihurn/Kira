"""Event orderings the plan's transition tables leave open."""

import pytest

from va_voice.core.events import (
    CancelReply,
    CommitTurn,
    DiscardDraftsOlderThan,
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


def test_late_final_inside_grace_window_cancels():
    fc = speaking()
    run(fc, VadStart(11.0), VadStop(11.2), Transcript(11.35, 1, "yeah"))
    assert fc.state == State.ASSISTANT_SPEAKING
    acts = fc.handle(Transcript(11.5, 2, "yeah but no"))
    assert acts == [CancelReply(7), StartDraft(2, "yeah but no")]
    assert fc.state == State.USER_PAUSED


def test_late_final_after_grace_window_is_ignored():
    fc = speaking()
    run(fc, VadStart(11.0), VadStop(11.2), Transcript(11.35, 1, "yeah"))
    assert fc.handle(Transcript(12.1, 2, "yeah but no")) == []
    assert fc.latest_text == ""
    # and that late text never becomes part of the next turn
    acts = run(fc, ReplyFinished(12.2, 7), VadStart(13.0), VadStop(13.5),
               SmartTurn(13.6, done=True))
    assert acts == []


def test_tick_closes_the_grace_window():
    fc = speaking()
    run(fc, VadStart(11.0), Transcript(11.35, 1, "yeah"), VadStop(11.4), Tick(11.7))
    assert fc.latest_text == "yeah"
    fc.handle(Tick(12.3))
    assert fc.latest_text == ""


def test_timeout_resume_after_stop_is_reviewed_during_grace():
    fc = speaking()
    run(fc, VadStart(11.0), VadStop(11.6), Tick(11.85))
    assert fc.handle(Transcript(11.95, 1, "stop")) == [CancelReply(7), StartDraft(1, "stop")]


def test_turn_end_during_grace_window_commits_on_cancel():
    fc = speaking()
    acts = run(fc, VadStart(11.0), Transcript(11.35, 1, "yeah"), VadStop(11.6),
               SmartTurn(11.65, done=True), Transcript(11.9, 2, "yeah but no"))
    assert acts == [Duck(), Unduck(), CancelReply(7), CommitTurn(2, "yeah but no")]
    assert fc.state == State.LISTENING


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


def test_late_final_while_paused_is_redrafted():
    fc = FloorController()
    run(fc, VadStart(0), Transcript(0.5, 1, "so"), VadStop(1.0))
    acts = fc.handle(Transcript(1.3, 2, "so then"))
    assert acts == [DiscardDraftsOlderThan(2), StartDraft(2, "so then")]
    assert fc.handle(SmartTurn(1.4, done=True)) == [CommitTurn(2, "so then")]


def test_turn_end_before_transcript_commits_when_text_arrives():
    fc = FloorController()
    assert run(fc, VadStart(1.0), VadStop(2.0), SmartTurn(2.1, done=True)) == []
    assert fc.state == State.USER_PAUSED
    assert fc.handle(Transcript(2.3, 1, "hello")) == [CommitTurn(1, "hello")]
    assert fc.state == State.LISTENING


def test_pending_turn_end_is_cleared_by_vad_start():
    fc = FloorController()
    acts = run(fc, VadStart(1.0), VadStop(2.0), SmartTurn(2.1, done=True), VadStart(2.2),
               VadStop(2.5), Transcript(2.7, 1, "hello"))
    assert acts == [DiscardDraftsOlderThan(1), StartDraft(1, "hello")]


def test_commit_does_not_leave_the_next_turn_pending():
    fc = FloorController()
    run(fc, VadStart(1.0), VadStop(2.0), SmartTurn(2.1, done=True), Transcript(2.3, 1, "hello"))
    acts = run(fc, VadStart(3.0), VadStop(3.5), Transcript(3.7, 2, "again"))
    assert acts == [DiscardDraftsOlderThan(2), StartDraft(2, "again")]


def test_pending_turn_end_survives_a_blank_cancel_handover():
    fc = speaking()
    run(fc, VadStart(11.0), VadStop(11.1), SmartTurn(11.15, done=True), ReplyFinished(11.2, 7))
    assert fc.state == State.USER_PAUSED
    assert fc.handle(Transcript(11.4, 1, "stop")) == [CommitTurn(1, "stop")]


def test_later_not_done_clears_pending_turn_end():
    fc = FloorController()
    acts = run(fc, VadStart(1.0), VadStop(2.0), SmartTurn(2.1, done=True),
               SmartTurn(2.2, done=False), Transcript(2.3, 1, "hello"))
    assert acts == [DiscardDraftsOlderThan(1), StartDraft(1, "hello")]


def mid_turn():
    """A committed turn, then the user starts another one before its reply arrives."""
    fc = FloorController()
    run(fc, VadStart(1.0), Transcript(1.2, 1, "so"), VadStop(1.5), SmartTurn(1.6, done=True),
        VadStart(2.0), Transcript(2.3, 2, "and also one more thing"))
    return fc


def test_reply_starting_while_user_paused_with_text_is_cancelled():
    fc = mid_turn()
    fc.handle(VadStop(2.35))
    assert fc.handle(ReplyStarted(2.4, 8, 3, False)) == [CancelReply(8)]
    assert fc.state == State.USER_PAUSED
    assert fc.latest_text == "and also one more thing"
    acts = run(fc, PhrasePlayed(2.5, 8, 2), ReplyFinished(2.6, 8), SmartTurn(2.7, done=True))
    assert acts == [CommitTurn(2, "and also one more thing")]


def test_reply_starting_while_user_speaks_with_text_is_cancelled():
    fc = mid_turn()
    assert fc.handle(ReplyStarted(2.4, 8, 3, False)) == [CancelReply(8)]
    assert fc.state == State.USER_SPEAKING
    assert fc.latest_text == "and also one more thing"
    assert fc.handle(ReplyFinished(2.5, 8)) == []
    assert fc.handle(VadStop(3.0)) == [StartDraft(2, "and also one more thing")]


@pytest.mark.parametrize("text", [None, "..."])
def test_reply_starting_while_user_speaks_without_words_ducks_and_classifies(text):
    fc = FloorController()
    fc.handle(VadStart(2.0))
    if text:
        fc.handle(Transcript(2.2, 1, text))
    assert fc.handle(ReplyStarted(2.4, 8, 3, False)) == [Duck()]
    assert fc.state == State.ASSISTANT_DUCKED
    assert fc.handle(Transcript(2.75, 2, "hang on")) == [CancelReply(8)]
    assert fc.state == State.USER_SPEAKING


def test_reply_starting_while_ducked_keeps_duck_and_resets_onset():
    fc = speaking()
    fc.handle(VadStart(11.0))
    assert fc.handle(ReplyStarted(11.2, 8, 3, False)) == []
    assert fc.state == State.ASSISTANT_DUCKED
    assert fc.handle(Tick(11.9)) == []
    assert fc.handle(Tick(12.05)) == [Unduck()]


def test_backchannel_on_last_phrase_of_a_statement_resumes():
    fc = speaking()
    acts = run(fc, PhrasePlayed(10.5, 7, 1), VadStart(11.0), Transcript(11.4, 1, "yeah"))
    assert acts == [Duck(), Unduck()]


def test_backchannel_in_the_audio_tail_is_a_turn():
    fc = speaking()
    acts = run(fc, PhrasePlayed(10.5, 7, 2), VadStart(11.0), Transcript(11.4, 1, "yeah"))
    assert acts == [Duck(), CancelReply(7)]


@pytest.mark.parametrize(("question", "second"), [(False, Unduck()), (True, CancelReply(7))])
def test_single_phrase_reply_takes_yeah_as_turn_only_after_a_question(question, second):
    fc = FloorController()
    fc.handle(ReplyStarted(10.0, reply_id=7, n_phrases=1, ends_with_question=question))
    assert run(fc, VadStart(11.0), Transcript(11.4, 1, "yeah")) == [Duck(), second]


def test_question_before_its_last_phrase_still_resumes():
    fc = speaking(q=True)
    acts = run(fc, PhrasePlayed(10.5, 7, 0), VadStart(11.0), Transcript(11.4, 1, "yeah"))
    assert acts == [Duck(), Unduck()]


def test_reviewed_backchannel_becomes_a_turn_in_the_audio_tail():
    fc = speaking()
    run(fc, VadStart(11.0), Transcript(11.35, 1, "yeah"))
    assert fc.handle(PhrasePlayed(11.5, 7, 1)) == []
    assert fc.handle(PhrasePlayed(11.9, 7, 2)) == [CancelReply(7)]
    assert fc.state == State.USER_SPEAKING and fc.latest_text == "yeah"


def test_reviewed_backchannel_becomes_a_turn_at_a_questions_last_phrase():
    fc = speaking(q=True)
    run(fc, VadStart(11.0), Transcript(11.35, 1, "yeah"))
    assert fc.handle(PhrasePlayed(11.9, 7, 1)) == [CancelReply(7)]


def test_reviewed_backchannel_in_grace_window_is_drafted_at_the_last_phrase():
    fc = speaking()
    run(fc, VadStart(11.0), Transcript(11.35, 1, "yeah"), VadStop(11.4))
    assert fc.handle(PhrasePlayed(11.7, 7, 2)) == [CancelReply(7), StartDraft(1, "yeah")]
    assert fc.state == State.USER_PAUSED


def test_last_phrase_after_grace_window_does_nothing():
    fc = speaking()
    run(fc, VadStart(11.0), Transcript(11.35, 1, "yeah"), VadStop(11.4))
    assert fc.handle(PhrasePlayed(12.5, 7, 2)) == []
    assert fc.state == State.ASSISTANT_SPEAKING


def test_late_backchannel_under_blank_review_at_last_phrase_cancels():
    fc = speaking(q=True)
    run(fc, VadStart(11.0), Tick(11.85))
    assert fc.handle(PhrasePlayed(11.9, 7, 1)) == []
    assert fc.handle(Transcript(12.0, 1, "yeah")) == [CancelReply(7)]


@pytest.mark.parametrize("text", ["...", "?", " - "])
def test_punctuation_only_never_drafts_or_commits(text):
    fc = FloorController()
    acts = run(fc, VadStart(0), Transcript(0.3, 1, text), VadStop(0.5), SmartTurn(0.6, done=True),
               Transcript(0.8, 2, text))
    assert acts == []
    assert fc.state == State.USER_PAUSED


@pytest.mark.parametrize("text", ["...", "?"])
def test_punctuation_only_never_cancels(text):
    fc = speaking()
    assert run(fc, VadStart(11.0), Transcript(11.35, 1, text)) == [Duck()]
    assert fc.handle(Tick(11.85)) == [Unduck()]
    assert fc.handle(Transcript(11.9, 2, text)) == []
    assert fc.handle(PhrasePlayed(12.0, 7, 2)) == []


def test_reply_starting_while_user_paused_without_words_is_treated_as_overlap():
    fc = FloorController()
    run(fc, VadStart(1.0), VadStop(2.0), SmartTurn(2.1, done=True))
    assert fc.handle(ReplyStarted(2.2, 8, 3, False)) == [Duck()]
    assert fc.state == State.ASSISTANT_DUCKED
    acts = fc.handle(Transcript(2.55, 1, "hello"))
    assert acts == [CancelReply(8), CommitTurn(1, "hello")]
    assert fc.state == State.LISTENING


def test_blip_after_commit_only_ducks_the_reply_briefly():
    fc = FloorController()
    run(fc, VadStart(1.0), Transcript(1.2, 1, "so"), VadStop(1.5), SmartTurn(1.6, done=True),
        VadStart(1.8), VadStop(1.9), SmartTurn(2.0, done=True))
    assert fc.handle(ReplyStarted(2.5, 8, 3, False)) == [Duck()]
    assert fc.handle(Tick(3.0)) == []
    assert fc.handle(Tick(3.35)) == [Unduck()]
    assert fc.state == State.ASSISTANT_SPEAKING
    fc.handle(ReplyFinished(5.0, 8))
    assert fc.state == State.LISTENING
    acts = run(fc, VadStart(6.0), Transcript(6.2, 2, "next"), VadStop(6.5),
               SmartTurn(6.6, done=True), ReplyStarted(7.0, 9, 3, False))
    assert acts == [StartDraft(2, "next"), CommitTurn(2, "next")]
    assert fc.state == State.ASSISTANT_SPEAKING
