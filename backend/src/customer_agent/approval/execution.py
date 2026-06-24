from customer_agent.approval.schemas import (
    ApprovalRequest,
    ControlledToolAuditEvent,
    ControlledToolExecutionResponse,
)
from customer_agent.domain.enums import Intent
from customer_agent.tool_runtime.runtime import ToolRuntime
from customer_agent.tool_runtime.schemas import ToolCallRequest
from customer_agent.tools.write_tools import build_write_tool_registry


class ApprovalExecutionService:
    def __init__(self) -> None:
        self._executed_idempotency_keys: set[str] = set()

    def execute(self, approval: ApprovalRequest) -> ControlledToolExecutionResponse:
        idempotency_key = f"{approval.tool_name}:{approval.approval_id}"
        if idempotency_key in self._executed_idempotency_keys:
            return self._blocked(approval, idempotency_key, "idempotency_key_reused")

        runtime = ToolRuntime(build_write_tool_registry())
        result = runtime.run(
            ToolCallRequest(
                trace_id=approval.trace_id,
                intent=Intent.REFUND_REQUEST,
                tool_name=approval.tool_name,
                args=approval.args_masked,
                allowed_tools={approval.tool_name},
                approval_status=approval.approval_status,
                idempotency_key=idempotency_key,
            )
        )
        if result.status == "success":
            self._executed_idempotency_keys.add(idempotency_key)
            return ControlledToolExecutionResponse(
                approval_id=approval.approval_id,
                trace_id=approval.trace_id,
                tool_name=approval.tool_name,
                status="success",
                result=result.result,
                idempotency_key=idempotency_key,
                audit_event=ControlledToolAuditEvent(
                    action="refund.executed",
                    actor="tool",
                    detail="approved execution completed",
                    resource_type=approval.resource_type,
                    resource_id=approval.resource_id,
                ),
            )
        return self._blocked(approval, idempotency_key, result.block_reason or "tool_blocked")

    def _blocked(
        self,
        approval: ApprovalRequest,
        idempotency_key: str,
        reason: str,
    ) -> ControlledToolExecutionResponse:
        return ControlledToolExecutionResponse(
            approval_id=approval.approval_id,
            trace_id=approval.trace_id,
            tool_name=approval.tool_name,
            status="blocked",
            block_reason=reason,
            idempotency_key=idempotency_key,
            audit_event=ControlledToolAuditEvent(
                action="refund.blocked",
                actor="tool",
                detail=reason,
                resource_type=approval.resource_type,
                resource_id=approval.resource_id,
            ),
        )


approval_execution_service = ApprovalExecutionService()