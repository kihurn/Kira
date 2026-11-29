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
    assert r.commit(5) == ("d5", [])
    assert r.allow_side_effects(5) is True and r.allow_side_effects(4) is False

def test_commit_unknown_returns_no_handle():
    assert DraftRegistry[str]().commit(9) == (None, [])

def test_commit_returns_every_dropped_handle():
    r = DraftRegistry[str]()
    r.register(1, "d1"); r.register(2, "d2"); r.register(3, "d3")
    assert r.commit(2) == ("d2", ["d1", "d3"])
    assert r.accept_result(1) is False and r.accept_result(3) is False

def test_commit_unknown_drops_and_returns_all():
    r = DraftRegistry[str]()
    r.register(1, "d1")
    assert r.commit(9) == (None, ["d1"])
    assert r.allow_side_effects(9) is True
