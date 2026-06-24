from customer_agent.domain.enums import MemoryScope, MemorySourceType
from customer_agent.memory.schemas import MemoryWriteDecision, MemoryWriteRequest


class MemoryPolicy:
    def evaluate_write(self, request: MemoryWriteRequest) -> MemoryWriteDecision:
        low_trust_sources = {MemorySourceType.USER_INPUT, MemorySourceType.AGENT_INFERENCE}
        if request.requested_scope == MemoryScope.LONG_TERM and request.source_type in low_trust_sources:
            return MemoryWriteDecision(
                allowed=False,
                reason="low_trust_source_cannot_write_long_term",
            )
        return MemoryWriteDecision(allowed=True, reason="allowed")
