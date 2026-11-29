"""Session and turn records sent from the desktop to the hub."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, model_validator

from va_contracts.hub import LexiconEntry, MemoryOp


class TurnRecord(BaseModel):
    turn_id: int
    role: Literal["user", "assistant"]
    text: str
    heard_text: str | None = None
    interrupted: bool = False
    mood: str | None = None
    t_start: float
    t_end: float

    @model_validator(mode="after")
    def _heard_text_assistant_only(self) -> "TurnRecord":
        if self.role == "user" and self.heard_text is not None:
            raise ValueError("heard_text must be None for user turns")
        return self


class SessionIngest(BaseModel):
    session_id: str
    started_at: datetime
    ended_at: datetime
    turns: list[TurnRecord]
    summary: str
    facts: list[MemoryOp]
    new_terms: list[LexiconEntry] = []


class SessionIngestResponse(BaseModel):
    session_note_path: str
    facts_applied: int
    facts_deferred: int
