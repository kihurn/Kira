from va_voice.core.drafts import DraftRegistry

def test_stale_result_rejected():
    r = DraftRegistry[str]()
    r.register(1, "d1"); r.register(2, "d2")
    assert r.invalidate_older_than(2) == ["d1"]
    assert r.accept_result(1) is False and r.accept_result(2) is True

def test_side_effects_only_after_commit():
    r = DraftRegistry[str]()
    r.register(5, "d5")
    assert r.allow_side_effects(5) is False
    assert r.commit(5) == "d5"
    assert r.allow_side_effects(5) is True and r.allow_side_effects(4) is False

def test_commit_unknown_returns_none():
    assert DraftRegistry[str]().commit(9) is None
