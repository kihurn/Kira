import pytest
from pydantic import ValidationError

from va_contracts.hub import (
    MemoryOp,
    NoteResponse,
    NoteType,
    SearchHit,
    SearchRequest,
    validate_note_path,
)


def test_search_request_defaults():
    r = SearchRequest(query="mom trip")
    assert r.k == 5 and r.types is None and r.expand_links is False


def test_search_request_rejects_empty_query():
    with pytest.raises(ValidationError):
        SearchRequest(query="")


def test_replace_requires_old_fact():
    with pytest.raises(ValidationError):
        MemoryOp(op="replace", type=NoteType.event, entity="Mom trip", fact="9 days", source="s1")


def test_delete_requires_old_fact():
    with pytest.raises(ValidationError):
        MemoryOp(op="delete", type=NoteType.event, entity="Mom trip", fact="9 days", source="s1")


def test_non_ascii_round_trip():
    hit = SearchHit(
        note_path="Assistant/Memory/Places/Jalan Jasmin.md",
        heading="成都",
        text="Jalan Jasmin, Cheras",
        score=0.5,
        frontmatter={"places": ["Jalan Jasmin"]},
    )
    assert SearchHit.model_validate_json(hit.model_dump_json()) == hit


@pytest.mark.parametrize("bad", ["/etc/passwd", "../x.md", "a/../../b.md", "a\\b.md", "C:/x.md"])
def test_note_path_traversal_rejected(bad):
    with pytest.raises(ValueError):
        validate_note_path(bad)


@pytest.mark.parametrize("model", [SearchHit, NoteResponse])
def test_note_path_validated_on_models(model):
    with pytest.raises(ValidationError):
        model(note_path="../x.md", heading="", text="", score=0, frontmatter={}, body="")
