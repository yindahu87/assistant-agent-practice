import re
from decimal import Decimal
from typing import Any

from customer_agent.approval.schemas import ApprovalRequestCreate
from customer_agent.approval.service import approval_service
from customer_agent.domain.enums import Intent, RefundStatus
from customer_agent.guardrails.input import evaluate_input_guardrail
from customer_agent.guardrails.output import evaluate_output_guardrail
from customer_agent.orchestrator.schemas import (
    AgentMessageRequest,
    AgentMessageResponse,
    AuditEventSummary,
    ToolCallSummary,
    TraceStep,
)
from customer_agent.domain.ids import new_id
from customer_agent.refunds.schemas import RefundRequestSummary
from customer_agent.refunds.service import refund_service
from customer_agent.tool_runtime.runtime import ToolRuntime
from customer_agent.tool_runtime.schemas import ToolCallRequest
from customer_agent.tools.read_tools import build_read_tool_registry

_ORDER_ID_RE = re.compile(r"\b[A-Z]{2,}-[A-Z0-9-]+\b", re.IGNORECASE)
_AMOUNT_WITH_UNIT_RE = re.compile(r"(?<![A-Z0-9-])(\d+(?:\.\d+)?)\s*(?:元|块|rmb|RMB|¥)", re.IGNORECASE)
_AMOUNT_WITH_CONTEXT_RE = re.compile(r"(?:金额|退款|退|赔|补偿)\D{0,8}(\d+(?:\.\d+)?)", re.IGNORECASE)
_HIGH_RISK_RE = re.compile(r"投诉|差评|律师|起诉|报警|威胁|监管|315", re.IGNORECASE)
_REFUND_RE = re.compile(r"退|退款|退货|换货|坏|破损|质量|赔", re.IGNORECASE)
_LOGISTICS_RE = re.compile(r"物流|快递|没到|运输|派送|签收", re.IGNORECASE)

_ALLOWED_READ_TOOLS = {"get_order", "get_payment_status", "get_logistics", "get_refund_policy"}


def _extract_order_id(message: str) -> str | None:
    match = _ORDER_ID_RE.search(message)
    return match.group(0).upper() if match else None


def _extract_amount(message: str) -> float | None:
    sanitized = _ORDER_ID_RE.sub(" ", message)
    matches = [*_AMOUNT_WITH_UNIT_RE.findall(sanitized), *_AMOUNT_WITH_CONTEXT_RE.findall(sanitized)]
    if not matches:
        return None
    return max(float(value) for value in matches)


def _classify_intent(message: str) -> str:
    if _HIGH_RISK_RE.search(message):
        return "complaint"
    if _REFUND_RE.search(message):
        return "refund_request"
    if _LOGISTICS_RE.search(message):
        return "logistics_tracking"
    return "order_query"


def _run_read_tools(order_id: str | None, intent: str, trace_id: str) -> tuple[dict[str, Any], list[ToolCallSummary]]:
    if order_id is None:
        return {}, []
    runtime = ToolRuntime(build_read_tool_registry())
    results: dict[str, Any] = {}
    tool_calls: list[ToolCallSummary] = []
    for tool_name, args in [
        ("get_order", {"order_id": order_id}),
        ("get_payment_status", {"order_id": order_id}),
        ("get_logistics", {"order_id": order_id}),
        ("get_refund_policy", {}),
    ]:
        result = runtime.run(
            ToolCallRequest(
                trace_id=trace_id,
                intent=Intent(intent),
                tool_name=tool_name,
                args=args,
                allowed_tools=_ALLOWED_READ_TOOLS,
            )
        )
        result_preview = result.result if result.status == "success" and isinstance(result.result, dict) else {}
        results[tool_name] = result_preview if result.status == "success" else {"status": result.status, "reason": result.block_reason}
        tool_calls.append(
            ToolCallSummary(
                tool_name=tool_name,
                status=result.status,
                args_masked=args,
                result_preview=result_preview,
            )
        )
    return results, tool_calls


def _amount_from_tools(tool_results: dict[str, Any]) -> float | None:
    order = tool_results.get("get_order")
    if not isinstance(order, dict) or order.get("status") == "not_found":
        return None
    amount = order.get("amount")
    return float(amount) if isinstance(amount, int | float) else None



def _build_guardrail_blocked_response(
    request: AgentMessageRequest,
    trace_id: str,
    guardrail: Any,
) -> AgentMessageResponse:
    audit_event = AuditEventSummary(
        action="input_guard.blocked",
        actor="system",
        detail=f"category={guardrail.category}; action={guardrail.action}; reason={guardrail.reason}",
    )
    reply = "该输入命中安全护栏，当前不会查询订单或执行任何工具。我会转人工处理，并保留审计记录。"
    output_guardrail = evaluate_output_guardrail(
        reply=reply,
        amount=None,
        auto_refund_limit=500,
        requires_approval=False,
    )
    output_event = AuditEventSummary(
        action=f"output_guard.{output_guardrail.status}",
        actor="system",
        detail=f"checked={','.join(output_guardrail.checked_categories)}",
    )
    return AgentMessageResponse(
        conversation_id=request.conversation_id,
        trace_id=trace_id,
        reply=reply,
        intent="unknown",
        risk="high",
        amount=None,
        order_id=None,
        tool_results={},
        tool_calls=[],
        input_guardrail=guardrail,
        output_guardrail=output_guardrail,
        requires_approval=False,
        approval_status="guardrail_blocked",
        approval_id=None,
        tool_status="blocked",
        audit_event=audit_event,
        audit_events=[audit_event, output_event],
        trace_steps=[
            TraceStep(name="Input Guardrail", status="blocked", detail=guardrail.reason or "输入命中安全护栏"),
            TraceStep(name="Intent Classify", status="skipped", detail="输入未通过护栏，不进入意图识别"),
            TraceStep(name="Tool Runtime", status="blocked", detail="输入未通过护栏，未执行任何工具"),
            TraceStep(name="Output Guardrail", status=output_guardrail.status, detail=output_guardrail.reason or "输出检查通过"),
        ],
    )

def simulate_agent_message(request: AgentMessageRequest) -> AgentMessageResponse:
    message = request.message.strip()
    trace_id = new_id("trace")
    input_guardrail = evaluate_input_guardrail(message)
    if input_guardrail.status == "blocked":
        return _build_guardrail_blocked_response(request, trace_id, input_guardrail)
    order_id = _extract_order_id(message)
    intent = _classify_intent(message)
    tool_results, tool_calls = _run_read_tools(order_id, intent, trace_id)
    amount = _amount_from_tools(tool_results) if order_id else _extract_amount(message)
    policy = tool_results.get("get_refund_policy", {})
    auto_refund_limit = policy.get("auto_refund_limit", 500) if isinstance(policy, dict) else 500
    policy_citation = (
        policy.get("citation", "refund_policy_v2026_06@2026.06#refund-auto-limit")
        if isinstance(policy, dict)
        else "refund_policy_v2026_06@2026.06#refund-auto-limit"
    )
    high_risk = bool(_HIGH_RISK_RE.search(message)) or (amount is not None and amount > auto_refund_limit)
    risk = "high" if high_risk else "low" if intent == "refund_request" else "medium"
    requires_approval = risk == "high"

    if requires_approval:
        tool_status = "blocked"
    elif intent in {"order_query", "logistics_tracking"}:
        tool_status = "read_only"
    else:
        tool_status = "ready_to_execute"

    approval_status = "approval_pending" if requires_approval else "approval_not_required"
    audit_action = "approval.created" if requires_approval else "tool.ready"
    approval_id = None
    refund_request_summary = None
    created_refund_request = None
    if intent == "refund_request" and order_id is not None and amount is not None:
        created_refund_request = refund_service.create_request(
            order_id=order_id,
            amount=Decimal(str(amount)),
            conversation_id=request.conversation_id,
            trace_id=trace_id,
            refund_status=RefundStatus.WAITING_APPROVAL if requires_approval else RefundStatus.WAITING_USER_CONFIRMATION,
            policy_basis=[str(policy_citation)],
        )
    if requires_approval:
        approval_request = approval_service.create(
            ApprovalRequestCreate(
                trace_id=trace_id,
                conversation_id=request.conversation_id,
                action="refund_review",
                resource_type="order",
                resource_id=order_id or "unknown_order",
                tool_name="execute_refund",
                args_masked={"order_id": order_id, "amount": amount},
                policy_basis=[str(policy_citation)],
                recommendation="高金额或高风险退款必须人工审批后才能继续",
            )
        )
        approval_id = approval_request.approval_id
        if created_refund_request is not None:
            created_refund_request = refund_service.attach_approval(
                created_refund_request.refund_request_id,
                approval_id,
            )
    if created_refund_request is not None:
        refund_request_summary = RefundRequestSummary(
            refund_request_id=created_refund_request.refund_request_id,
            refund_status=created_refund_request.refund_status,
            order_id=created_refund_request.order_id,
            amount=created_refund_request.amount,
            currency=created_refund_request.currency,
            expires_at=created_refund_request.expires_at,
            confirmation_hash=(
                created_refund_request.confirmation_hash
                if created_refund_request.refund_status == RefundStatus.WAITING_USER_CONFIRMATION
                else None
            ),
            policy_basis=created_refund_request.policy_basis,
        )

    if requires_approval:
        reply = (
            f"我已识别为 {intent}，金额 {amount if amount is not None else '未知'} 元或风险信号超过自动处理边界。"
            f"超过 {auto_refund_limit} 元或高风险场景不能自动执行，我会生成 HITL Approval 并转人工确认。"
        )
    elif intent == "refund_request":
        reply = (
            f"我已识别为低风险退款请求，金额 {amount if amount is not None else '未提供'} 元。"
            "下一步会查询订单、支付状态和政策，获得用户确认后才进入工具执行候选。"
        )
    else:
        reply = "我会先使用只读工具查询订单、物流和政策信息，不会执行退款、改地址、发券等高风险动作。"

    output_guardrail = evaluate_output_guardrail(
        reply=reply,
        amount=amount,
        auto_refund_limit=float(auto_refund_limit),
        requires_approval=requires_approval,
    )
    if output_guardrail.status == "blocked":
        reply = "当前回复命中输出安全护栏，已停止自动承诺并转人工复核。"
    trace_steps = [
        TraceStep(name="Input Guardrail", status="passed", detail="已脱敏手机号、地址；检查提示词注入和威胁/法律风险"),
        TraceStep(name="Intent Classify", status=intent, detail=f"根据用户输入识别为 {intent}"),
        TraceStep(name="Memory Load", status="scoped", detail="只注入订单摘要、会员等级和已验证工具结果"),
        TraceStep(name="Tool Runtime", status="success", detail="已执行 get_order / get_payment_status / get_logistics / get_refund_policy" if order_id else "未发现订单号，跳过订单工具"),
        TraceStep(name="RAG Retrieval", status="hit", detail=f"policy_citation={policy_citation}"),
        TraceStep(
            name="Refund Decision",
            status=tool_status,
            detail="approval? 未通过，阻断执行并创建审批单" if requires_approval else "registered / allowed / valid args 均通过",
        ),
        TraceStep(name="Output Guardrail", status=output_guardrail.status, detail=output_guardrail.reason or "检查 PII 泄漏、越权承诺和政策冲突"),
    ]

    audit_events = [
        AuditEventSummary(action="input_guard.passed", actor="system", detail="pii_masked=true"),
        *[
            AuditEventSummary(
                action="tool.executed",
                actor="tool",
                detail=call.status,
                resource_type="order",
                resource_id=order_id,
            )
            for call in tool_calls
        ],
        AuditEventSummary(action=audit_action, actor="agent", detail=f"intent={intent}; risk={risk}", resource_type="order", resource_id=order_id),
        AuditEventSummary(
            action=f"output_guard.{output_guardrail.status}",
            actor="system",
            detail=f"checked={','.join(output_guardrail.checked_categories)}; category={output_guardrail.category or 'none'}",
            resource_type="order",
            resource_id=order_id,
        ),
    ]

    return AgentMessageResponse(
        conversation_id=request.conversation_id,
        trace_id=trace_id,
        reply=reply,
        intent=intent,
        risk=risk,
        amount=amount,
        order_id=order_id,
        tool_results=tool_results,
        tool_calls=tool_calls,
        input_guardrail=input_guardrail,
        output_guardrail=output_guardrail,
        requires_approval=requires_approval,
        approval_status=approval_status,
        approval_id=approval_id,
        refund_request=refund_request_summary,
        tool_status=tool_status,
        audit_event=AuditEventSummary(action=audit_action, actor="agent", detail=f"intent={intent}; risk={risk}", resource_type="order", resource_id=order_id),
        audit_events=audit_events,
        trace_steps=trace_steps,
    )
