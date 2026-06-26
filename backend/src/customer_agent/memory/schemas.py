from typing import Any

from pydantic import BaseModel

from customer_agent.domain.enums import MemoryScope, MemorySourceType


class MemoryWriteRequest(BaseModel):
    source_type: MemorySourceType
    requested_scope: MemoryScope
    content_masked: dict[str, Any]
    trace_id: str


class MemoryWriteDecision(BaseModel):
    allowed: bool
    reason: str
    trust_level: str
    allowed_scopes: list[MemoryScope]
