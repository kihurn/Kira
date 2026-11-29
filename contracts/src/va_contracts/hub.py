"""Hub REST API contract. The knowledge hub (any stack) must pass against these shapes.

All routes are versioned under /v1 and require ``Authorization: Bearer <token>``.
"""

from datetime import datetime
from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, Field, model_validator

API_PREFIX = "/v1"

ENDPOINTS = {
    "search": "POST /v1/search",
    "note": "GET /v1/notes/{note_path}",
    "profile": "GET /v1/profile",
    "lexicon_get": "GET /v1/lexicon",
    "lexicon_add": "POST /v1/lexicon",
    "memory": "POST /v1/memory",
    "session": "POST /v1/sessions",
    "health": "GET /v1/health",
}


def validate_note_path(p: str) -> str:
    """Reject paths that could escape the vault: absolute, drive-letter, ``..`` or backslash."""
    # ":" in the first segment catches Windows drive paths such as "C:/x.md".
    parts = p.split("/")
    if p.startswith("/") or "\\" in p or ".." in parts or ":" in parts[0]:
        raise ValueError(f"unsafe note path: {p!r}")
    return p


NotePath = Annotated[str, AfterValidator(validate_note_path)]


class NoteType(str, Enum):
    person = "person"
    place = "place"
    preference = "preference"
    event = "event"
    session = "session"
    profile = "profile"


class SearchRequest(BaseModel):
    query: str = Field(min_length=1)
    k: int = Field(default=5, ge=1, le=50)
    types: list[NoteType] | None = None
    expand_links: bool = False


class SearchHit(BaseModel):
    note_path: NotePath
    heading: str
    text: str
    score: float
    frontmatter: dict[str, Any]
    via_link: bool = False


class SearchResponse(BaseModel):
    hits: list[SearchHit]
    took_ms: float


class MemoryOp(BaseModel):
    op: Literal["upsert", "delete", "replace"]
    type: NoteType
    entity: str = Field(min_length=1)
    fact: str
    old_fact: str | None = None
    source: str

    @model_validator(mode="after")
    def _old_fact_required(self) -> "MemoryOp":
        if self.op in ("replace", "delete") and not self.old_fact:
            raise ValueError(f"op={self.op!r} requires old_fact")
        return self


class WriteMemoryRequest(BaseModel):
    ops: list[MemoryOp]


class WriteMemoryResponse(BaseModel):
    applied: int
    deferred: list[str]
    skipped: list[str]


class LexiconEntry(BaseModel):
    term: str
    respelling: str | None = None
    stt_hint: bool = True


class LexiconResponse(BaseModel):
    entries: list[LexiconEntry]


class ProfileResponse(BaseModel):
    markdown: str
    updated_at: datetime


class NoteResponse(BaseModel):
    note_path: NotePath
    frontmatter: dict[str, Any]
    body: str


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    notes_indexed: int
    embed_model: str
