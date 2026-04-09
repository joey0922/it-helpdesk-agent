from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    session_id: str = Field(..., min_length=3)
    user_id: str = Field(..., min_length=2)
    message: str = Field(..., min_length=3)


class ChatEvent(BaseModel):
    type: str
    data: dict[str, Any]
