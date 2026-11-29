from va_voice.core.events import *
from va_voice.core.floor import FloorController

def speaking(fc, n=3, q=False):
    fc.handle(ReplyStarted(10.0, reply_id=7, n_phrases=n, ends_with_question=q))

def test_yeah_mid_reply_resumes():
    fc = FloorController(); speaking(fc)
    acts = fc.handle(VadStart(11.0)) + fc.handle(Transcript(11.35, 1, "yeah"))
    assert acts == [Duck(), Unduck()] and fc.state == State.ASSISTANT_SPEAKING
    acts = fc.handle(Tick(12.0))
    assert not any(isinstance(a, CommitTurn) for a in acts)

def test_wait_cancels_and_becomes_user_turn():
    fc = FloorController(); speaking(fc)
    fc.handle(PhrasePlayed(10.5, 7, 0))
    acts = fc.handle(VadStart(11.0)) + fc.handle(Transcript(11.4, 1, "wait I meant Friday"))
    assert acts == [Duck(), CancelReply(7)] and fc.state == State.USER_SPEAKING
    acts = fc.handle(VadStop(11.8)) + fc.handle(SmartTurn(11.9, done=True))
    assert CommitTurn(1, "wait I meant Friday") in acts

def test_yeah_after_question_is_an_answer():
    fc = FloorController(); speaking(fc, n=2, q=True)
    fc.handle(PhrasePlayed(10.5, 7, 0))
    acts = fc.handle(VadStart(11.0)) + fc.handle(Transcript(11.4, 1, "yeah"))
    assert CancelReply(7) in acts

def test_cough_resumes():
    fc = FloorController(); speaking(fc)
    acts = fc.handle(VadStart(11.0)) + fc.handle(UserNonSpeech(11.1, "cough"))
    assert acts == [Duck(), Unduck()]

def test_no_words_times_out_to_resume():
    fc = FloorController(); speaking(fc)
    fc.handle(VadStart(11.0))
    assert fc.handle(Tick(11.5)) == []
    assert fc.handle(Tick(11.85)) == [Unduck()]

def test_backchannel_that_turns_substantive_cancels_later():
    fc = FloorController(); speaking(fc)
    acts = fc.handle(VadStart(11.0)) + fc.handle(Transcript(11.35, 1, "yeah"))
    assert acts == [Duck(), Unduck()]
    acts = fc.handle(Transcript(11.9, 2, "yeah but no, Friday"))
    assert acts == [CancelReply(7)] and fc.state == State.USER_SPEAKING
    assert fc.latest_text == "yeah but no, Friday"

def test_backchannel_review_ends_after_grace_window():
    fc = FloorController(); speaking(fc)
    fc.handle(VadStart(11.0)); fc.handle(Transcript(11.35, 1, "yeah"))
    assert fc.handle(VadStop(11.6)) == [] and fc.state == State.ASSISTANT_SPEAKING
    assert fc.handle(Transcript(11.9, 2, "yeah")) == []
    assert fc.handle(Transcript(12.5, 3, "yeah but no")) == []
    assert fc.state == State.ASSISTANT_SPEAKING and fc.latest_text == ""

def test_reply_finished_while_ducked_not_stuck():
    fc = FloorController(); speaking(fc)
    fc.handle(VadStart(11.0))
    acts = fc.handle(ReplyFinished(11.1, 7))
    assert Unduck() in acts and fc.state == State.USER_SPEAKING
