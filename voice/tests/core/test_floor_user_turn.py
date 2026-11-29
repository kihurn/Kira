from va_voice.core.events import *
from va_voice.core.floor import FloorController, FloorConfig

def run(fc, events):
    out = []
    for e in events:
        out += fc.handle(e)
    return out

def test_thinking_pause_stays_silent():
    fc = FloorController()
    acts = run(fc, [VadStart(0), Transcript(0.5, 1, "so I was thinking"), VadStop(1.0),
                    SmartTurn(1.1, done=False)])
    assert acts == [StartDraft(1, "so I was thinking")]
    assert fc.state == State.USER_PAUSED

def test_cue_only_when_enabled():
    fc = FloorController(FloorConfig(cues_enabled=frozenset({"backchannel"})))
    acts = run(fc, [VadStart(0), Transcript(0.5, 1, "so"), VadStop(1), SmartTurn(1.1, done=False)])
    assert PlayCue("backchannel") in acts

def test_done_commits_latest_revision_and_discards_old_draft():
    fc = FloorController()
    acts = run(fc, [VadStart(0), Transcript(0.4, 1, "Thursday"), VadStop(0.6),
                    VadStart(0.9), Transcript(1.2, 2, "Thursday, actually Friday"), VadStop(1.5),
                    SmartTurn(1.6, done=True)])
    assert DiscardDraftsOlderThan(2) in acts
    assert acts[-1] == CommitTurn(2, "Thursday, actually Friday")
    assert fc.state == State.LISTENING

def test_late_older_revision_ignored():
    fc = FloorController()
    run(fc, [VadStart(0), Transcript(0.5, 2, "newer"), Transcript(0.6, 1, "older")])
    assert fc.latest_text == "newer"

def test_blank_transcript_never_commits():
    fc = FloorController()
    acts = run(fc, [VadStart(0), Transcript(0.3, 1, "  "), VadStop(0.5), SmartTurn(0.6, done=True)])
    assert not any(isinstance(a, (CommitTurn, StartDraft)) for a in acts)
