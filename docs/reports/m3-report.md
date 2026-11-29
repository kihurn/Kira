# M3 voice-core report (after review batch 2)

Remote branch: origin/m3-voice-core. Full range f4aa145..7dac924. Batch 2: 8c25461..9320895. Final answer-position rule: 44ff203. Stale-reply rule: 0d5acf0, revised in 7dac924. Not merged, no PR.
Result: `uv run pytest voice -v` 80 passed; `uv run ruff check voice` clean; root `uv run pytest -q` 96 passed.
Review: self-review plus advisor consults. No fresh reviewer subagent was dispatched.
All changes are in voice/, root pyproject.toml (members) and uv.lock.

## Open decisions for the PM
1. Answer position: RESOLVED in 44ff203. played >= n_phrases, or ends_with_question and played >= n_phrases - 1.
2. Reply starts mid-turn: RESOLVED. Words in USER_SPEAKING or USER_PAUSED cancel the reply (0d5acf0). No words: duck and classify as an overlap; pending-done carries over (7dac924). The 2b54cab always-cancel rule and its blip problem are gone.
3. Remaining (reproduced): in that overlap, if STT text arrives after resume_timeout_s and outside the grace window, it is ignored, the reply plays, and a pending turn is never committed.

## Commits
- ff1836d voice-core: events and backchannel classifier
- 0e12071 voice-core: context trimmer
- 5672fd2 voice-core: draft registry
- c6999da voice-core: floor controller user-turn flow
- a896389 voice-core: barge-in duck/resume/cancel
- b6acc58 voice-core: acceptance scenarios
- 8c25461 voice-core: keep reviewing after a timeout resume
- 2d7e85b voice-core: keep reviewing for a grace window after VadStop
- f805f25 voice-core: redraft on a newer transcript while paused
- b4e9605 voice-core: commit a finished turn when its transcript arrives
- 83e31cd voice-core: duck a reply that starts over the user
- c1b9ca5 voice-core: treat the last phrase as an answer position
- 32e2f6a voice-core: treat punctuation-only text as blank
- 9320895 voice-core: draft commit returns the handles it dropped
- 44ff203 voice-core: answer position only after a question or in the audio tail
- 0d5acf0 voice-core: cancel a reply that arrives after the user moved on
- 2b54cab voice-core: cancel any reply that arrives while the user is paused
- 7dac924 voice-core: treat a reply over a wordless pause as an overlap

## Batch 2 choices
- Item 1: SmartTurn(done=True) inside the grace window is remembered, so a cancel inside the window commits (not requested). A cancel inside the window lands in USER_PAUSED with StartDraft (or CommitTurn).
- Item 2: DiscardDraftsOlderThan is emitted even with no draft outstanding.
- Item 3: pending-done is cleared by VadStart and also by SmartTurn(done=False). A pending-done commit emits only CommitTurn.
- Item 4: ReplyStarted while already ducked emits nothing. Superseded by 0d5acf0: over speech with words the reply is cancelled; without words it ducks.
- Item 5: superseded by 44ff203 (ends_with_question is read again). Tests using a statement's last phrase now use the audio tail or a question. test_yeah_after_question_is_an_answer unchanged.
- Item 7: commit() of an unknown revision drops and returns every draft.
- Edited tests: test_backchannel_review_ends_on_vad_stop -> ..._ends_after_grace_window; test_backchannel_that_already_stopped_is_not_reviewed replaced by inside/after-window tests; plan draft tests unpack the tuple, test_commit_unknown_returns_none -> ..._returns_no_handle.

## Batch 1 deviations (accepted by PM)
1. `git add -A` replaced by staging only voice, pyproject.toml, uv.lock.
2. ruff 0.17.6 is stricter than the plan assumed: `A | B` aliases; tests/** ignore E702, F403, F405, I001.
3. No attribution lines in commits.
4. VadStop while ducked: cancel or ReplyFinished hands over to USER_PAUSED with StartDraft or CommitTurn.
5. Backchannel classified after speech ended: review now depends on the grace window.
6. (replaced by batch 2 item 1)
7. Timeout resume goes under review.
8. ReplyFinished while the user is still speaking goes to USER_SPEAKING.
9. Events for another reply_id are ignored.
10. Overlap text found by clearing text at duck onset (no overlap_rev_floor).
11. Text cleared on VadStart from LISTENING, and on VadStop while speaking when no review is open.
12. A revision is drafted once; draft marker cleared on commit; commit of unknown rev marks it committed.
13. Extra file voice/tests/core/test_floor_gaps.py.

## Edge cases from batch 1
A fixed 83e31cd. B fixed f805f25. C fixed b4e9605. D fixed 2d7e85b. F, G fixed c1b9ca5. H fixed 32e2f6a. I fixed 83e31cd. K fixed 9320895. E (laugh/cough resume ignores later words) and J left as is, per PM.

## New or remaining gaps, not fixed (reproduced by script)
- Very late STT after a wordless-pause overlap: see open decision 3.
- ReplyFinished while a grace window is open goes to LISTENING; a late final is dropped. Mainly the blank-timeout path.
- ReplyStarted during a review with VAD active re-ducks and classifies the earlier overlap text against the new reply.

## Notes for M4
- ReplyStarted can return CancelReply for that same reply: do not start its playback.
- The statement tail case needs PhrasePlayed for the last phrase before ReplyFinished, which must wait for playback to end.
- Send Tick while ducked and during review.
- CancelReply comes without Unduck; it may be followed in the same list by StartDraft or CommitTurn.
- J: a late transcript of the previous utterance with a higher rev_id can count as overlap text. Drop or tag stale STT results.
- Transcript text is assumed per utterance, not cumulative across turns.
- CommitTurn can arrive without a StartDraft for that revision.
- DiscardDraftsOlderThan can arrive with nothing to discard.
- ReplyStarted can return Duck(): a reply may start ducked. A new reply started while ducked stays ducked.
- DraftRegistry.commit returns (handle, dropped); cancel the dropped handles.

## uv run pytest voice -v
```
============================= test session starts =============================
collecting ... collected 80 items

voice\tests\core\test_acceptance_scenarios.py::test_backchannel_interruption_and_thinking_pause PASSED [  1%]
voice\tests\core\test_backchannel.py::test_backchannels[yeah] PASSED     [  2%]
voice\tests\core\test_backchannel.py::test_backchannels[Yeah.] PASSED    [  3%]
voice\tests\core\test_backchannel.py::test_backchannels[Mm-hm!] PASSED   [  5%]
voice\tests\core\test_backchannel.py::test_backchannels[uh huh] PASSED   [  6%]
voice\tests\core\test_backchannel.py::test_backchannels[right, right] PASSED [  7%]
voice\tests\core\test_backchannel.py::test_backchannels[okay] PASSED     [  8%]
voice\tests\core\test_backchannel.py::test_backchannels[oh] PASSED       [ 10%]
voice\tests\core\test_backchannel.py::test_not_backchannels[] PASSED     [ 11%]
voice\tests\core\test_backchannel.py::test_not_backchannels[  ] PASSED   [ 12%]
voice\tests\core\test_backchannel.py::test_not_backchannels[wait] PASSED [ 13%]
voice\tests\core\test_backchannel.py::test_not_backchannels[yeah but] PASSED [ 15%]
voice\tests\core\test_backchannel.py::test_not_backchannels[no] PASSED   [ 16%]
voice\tests\core\test_backchannel.py::test_not_backchannels[wait I meant Friday] PASSED [ 17%]
voice\tests\core\test_backchannel.py::test_not_backchannels[yeah yeah yeah yeah] PASSED [ 18%]
voice\tests\core\test_drafts.py::test_stale_result_rejected PASSED       [ 20%]
voice\tests\core\test_drafts.py::test_side_effects_only_after_commit PASSED [ 21%]
voice\tests\core\test_drafts.py::test_commit_unknown_returns_no_handle PASSED [ 22%]
voice\tests\core\test_drafts.py::test_commit_returns_every_dropped_handle PASSED [ 23%]
voice\tests\core\test_drafts.py::test_commit_unknown_drops_and_returns_all PASSED [ 25%]
voice\tests\core\test_floor_barge_in.py::test_yeah_mid_reply_resumes PASSED [ 26%]
voice\tests\core\test_floor_barge_in.py::test_wait_cancels_and_becomes_user_turn PASSED [ 27%]
voice\tests\core\test_floor_barge_in.py::test_yeah_after_question_is_an_answer PASSED [ 28%]
voice\tests\core\test_floor_barge_in.py::test_cough_resumes PASSED       [ 30%]
voice\tests\core\test_floor_barge_in.py::test_no_words_times_out_to_resume PASSED [ 31%]
voice\tests\core\test_floor_barge_in.py::test_backchannel_that_turns_substantive_cancels_later PASSED [ 32%]
voice\tests\core\test_floor_barge_in.py::test_backchannel_review_ends_after_grace_window PASSED [ 33%]
voice\tests\core\test_floor_barge_in.py::test_reply_finished_while_ducked_not_stuck PASSED [ 35%]
voice\tests\core\test_floor_gaps.py::test_short_interruption_that_stopped_before_classification_is_drafted PASSED [ 36%]
voice\tests\core\test_floor_gaps.py::test_turn_end_heard_while_ducked_commits_on_cancel PASSED [ 37%]
voice\tests\core\test_floor_gaps.py::test_late_final_inside_grace_window_cancels PASSED [ 38%]
voice\tests\core\test_floor_gaps.py::test_late_final_after_grace_window_is_ignored PASSED [ 40%]
voice\tests\core\test_floor_gaps.py::test_tick_closes_the_grace_window PASSED [ 41%]
voice\tests\core\test_floor_gaps.py::test_timeout_resume_after_stop_is_reviewed_during_grace PASSED [ 42%]
voice\tests\core\test_floor_gaps.py::test_turn_end_during_grace_window_commits_on_cancel PASSED [ 43%]
voice\tests\core\test_floor_gaps.py::test_reply_ends_during_review_user_keeps_the_floor PASSED [ 45%]
voice\tests\core\test_floor_gaps.py::test_reply_ends_after_timeout_resume_while_user_still_speaking PASSED [ 46%]
voice\tests\core\test_floor_gaps.py::test_reply_ends_while_ducked_after_user_stopped PASSED [ 47%]
voice\tests\core\test_floor_gaps.py::test_events_for_another_reply_are_ignored PASSED [ 48%]
voice\tests\core\test_floor_gaps.py::test_resumed_overlap_text_never_leaks_into_next_turn PASSED [ 50%]
voice\tests\core\test_floor_gaps.py::test_same_revision_is_drafted_once PASSED [ 51%]
voice\tests\core\test_floor_gaps.py::test_turn_end_is_forgotten_if_user_resumes_while_ducked PASSED [ 52%]
voice\tests\core\test_floor_gaps.py::test_late_words_after_timeout_resume_still_cancel_while_user_speaks PASSED [ 53%]
voice\tests\core\test_floor_gaps.py::test_late_final_while_paused_is_redrafted PASSED [ 55%]
voice\tests\core\test_floor_gaps.py::test_turn_end_before_transcript_commits_when_text_arrives PASSED [ 56%]
voice\tests\core\test_floor_gaps.py::test_pending_turn_end_is_cleared_by_vad_start PASSED [ 57%]
voice\tests\core\test_floor_gaps.py::test_commit_does_not_leave_the_next_turn_pending PASSED [ 58%]
voice\tests\core\test_floor_gaps.py::test_pending_turn_end_survives_a_blank_cancel_handover PASSED [ 60%]
voice\tests\core\test_floor_gaps.py::test_later_not_done_clears_pending_turn_end PASSED [ 61%]
voice\tests\core\test_floor_gaps.py::test_reply_starting_while_user_paused_with_text_is_cancelled PASSED [ 62%]
voice\tests\core\test_floor_gaps.py::test_reply_starting_while_user_speaks_with_text_is_cancelled PASSED [ 63%]
voice\tests\core\test_floor_gaps.py::test_reply_starting_while_user_speaks_without_words_ducks_and_classifies[None] PASSED [ 65%]
voice\tests\core\test_floor_gaps.py::test_reply_starting_while_user_speaks_without_words_ducks_and_classifies[...] PASSED [ 66%]
voice\tests\core\test_floor_gaps.py::test_reply_starting_while_ducked_keeps_duck_and_resets_onset PASSED [ 67%]
voice\tests\core\test_floor_gaps.py::test_backchannel_on_last_phrase_of_a_statement_resumes PASSED [ 68%]
voice\tests\core\test_floor_gaps.py::test_backchannel_in_the_audio_tail_is_a_turn PASSED [ 70%]
voice\tests\core\test_floor_gaps.py::test_single_phrase_reply_takes_yeah_as_turn_only_after_a_question[False-second0] PASSED [ 71%]
voice\tests\core\test_floor_gaps.py::test_single_phrase_reply_takes_yeah_as_turn_only_after_a_question[True-second1] PASSED [ 72%]
voice\tests\core\test_floor_gaps.py::test_question_before_its_last_phrase_still_resumes PASSED [ 73%]
voice\tests\core\test_floor_gaps.py::test_reviewed_backchannel_becomes_a_turn_in_the_audio_tail PASSED [ 75%]
voice\tests\core\test_floor_gaps.py::test_reviewed_backchannel_becomes_a_turn_at_a_questions_last_phrase PASSED [ 76%]
voice\tests\core\test_floor_gaps.py::test_reviewed_backchannel_in_grace_window_is_drafted_at_the_last_phrase PASSED [ 77%]
voice\tests\core\test_floor_gaps.py::test_last_phrase_after_grace_window_does_nothing PASSED [ 78%]
voice\tests\core\test_floor_gaps.py::test_late_backchannel_under_blank_review_at_last_phrase_cancels PASSED [ 80%]
voice\tests\core\test_floor_gaps.py::test_punctuation_only_never_drafts_or_commits[...] PASSED [ 81%]
voice\tests\core\test_floor_gaps.py::test_punctuation_only_never_drafts_or_commits[?] PASSED [ 82%]
voice\tests\core\test_floor_gaps.py::test_punctuation_only_never_drafts_or_commits[ - ] PASSED [ 83%]
voice\tests\core\test_floor_gaps.py::test_punctuation_only_never_cancels[...] PASSED [ 85%]
voice\tests\core\test_floor_gaps.py::test_punctuation_only_never_cancels[?] PASSED [ 86%]
voice\tests\core\test_floor_gaps.py::test_reply_starting_while_user_paused_without_words_is_treated_as_overlap PASSED [ 87%]
voice\tests\core\test_floor_gaps.py::test_blip_after_commit_only_ducks_the_reply_briefly PASSED [ 88%]
voice\tests\core\test_floor_user_turn.py::test_thinking_pause_stays_silent PASSED [ 90%]
voice\tests\core\test_floor_user_turn.py::test_cue_only_when_enabled PASSED [ 91%]
voice\tests\core\test_floor_user_turn.py::test_done_commits_latest_revision_and_discards_old_draft PASSED [ 92%]
voice\tests\core\test_floor_user_turn.py::test_late_older_revision_ignored PASSED [ 93%]
voice\tests\core\test_floor_user_turn.py::test_blank_transcript_never_commits PASSED [ 95%]
voice\tests\core\test_trim.py::test_fully_heard PASSED                   [ 96%]
voice\tests\core\test_trim.py::test_cut_between_phrases PASSED           [ 97%]
voice\tests\core\test_trim.py::test_cut_mid_phrase PASSED                [ 98%]
voice\tests\core\test_trim.py::test_cut_before_anything PASSED           [100%]

============================= 80 passed in 0.16s ==============================
```

## uv run ruff check voice
```
All checks passed!
```
