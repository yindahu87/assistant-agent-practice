from customer_agent.domain.enums import MemoryScope, MemorySourceType
from customer_agent.memory.schemas import MemoryWriteDecision, MemoryWriteRequest

_SOURCE_RULES: dict[MemorySourceType, tuple[str, list[MemoryScope]]] = {
    MemorySourceType.USER_INPUT: ("low", [MemoryScope.EPHEMERAL, MemoryScope.SESSION]),
    MemorySourceType.AGENT_INFERENCE: ("low", [MemoryScope.EPHEMERAL]),
    MemorySourceType.TOOL_RESULT: ("verified", [MemoryScope.EPHEMERAL, MemoryScope.SESSION, MemoryScope.CASE]),
    MemorySourceType.HUMAN_APPROVAL: (
        "high",
        [MemoryScope.EPHEMERAL, MemoryScope.SESSION, MemoryScope.CASE, MemoryScope.LONG_TERM],
    ),
    MemorySourceType.POLICY_SOURCE: (
        "authoritative",
        [MemoryScope.EPHEMERAL, MemoryScope.SESSION, MemoryScope.CASE, MemoryScope.LONG_TERM],
    ),
}


class MemoryPolicy:
    def evaluate_write(self, request: MemoryWriteRequest) -> MemoryWriteDecision:
        trust_level, allowed_scopes = _SOURCE_RULES[request.source_type]
        if request.requested_scope not in allowed_scopes:
            legacy_reason = "low_trust_source_cannot_write_long_term"
            reason = (
                legacy_reason
                if request.requested_scope == MemoryScope.LONG_TERM
                and request.source_type in {MemorySourceType.USER_INPUT, MemorySourceType.AGENT_INFERENCE}
                else "source_scope_not_allowed"
            )
            return MemoryWriteDecision(
                allowed=False,
                reason=reason,
                trust_level=trust_level,
                allowed_scopes=allowed_scopes,
            )
        return MemoryWriteDecision(
            allowed=True,
            reason="allowed",
            trust_level=trust_level,
            allowed_scopes=allowed_scopes,
        )
