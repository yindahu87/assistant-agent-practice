from customer_agent.domain.enums import ApprovalStatus
from customer_agent.tool_runtime.registry import ToolRegistry
from customer_agent.tool_runtime.schemas import ToolCallRequest, ToolCallResult


class ToolRuntime:
    def __init__(self, registry: ToolRegistry) -> None:
        self._registry = registry

    def run(self, request: ToolCallRequest) -> ToolCallResult:
        definition = self._registry.get(request.tool_name)
        if definition is None:
            return self._blocked(request, "tool_not_registered")
        if request.tool_name not in request.allowed_tools:
            return self._blocked(request, "tool_not_allowed_for_intent")
        if definition.required_args.difference(request.args.keys()):
            return self._blocked(request, "invalid_args")
        if definition.requires_user_confirmation and not request.user_confirmed:
            return self._blocked(request, "user_confirmation_required")
        if (
            definition.requires_human_approval
            and request.approval_status != ApprovalStatus.APPROVAL_APPROVED
        ):
            return self._blocked(request, "approval_required")
        if definition.handler is None:
            return ToolCallResult(status="ready_to_execute", tool_name=request.tool_name)
        return ToolCallResult(
            status="success",
            tool_name=request.tool_name,
            result=definition.handler(request.args),
        )

    def _blocked(self, request: ToolCallRequest, reason: str) -> ToolCallResult:
        return ToolCallResult(status="blocked", tool_name=request.tool_name, block_reason=reason)