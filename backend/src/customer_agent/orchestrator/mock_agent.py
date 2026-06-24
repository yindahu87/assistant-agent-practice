import re

from customer_agent.orchestrator.schemas import (
    AgentMessageRequest,
    AgentMessageResponse,
    AuditEventSummary,
    TraceStep,
)

_ORDER_ID_RE = re.compile(r"\b[A-Z]{2,}-[A-Z0-9-]+\b", re.IGNORECASE)
_AMOUNT_WITH_UNIT_RE = re.compile(r"(?<![A-Z0-9-])(\d+(?:\.\d+)?)\s*(?:元|块|rmb|RMB|¥)", re.IGNORECASE)
_AMOUNT_WITH_CONTEXT_RE = re.compile(r"(?:金额|退款|退|赔|补偿)\D{0,8}(\d+(?:\.\d+)?)", re.IGNORECASE)
_HIGH_RISK_RE = re.compile(r"投诉|差评|律师|起诉|报警|威胁|监管|315", re.IGNORECASE)
_REFUND_RE = re.compile(r"退|退款|退货|换货|坏|破损|质量|赔", re.IGNORECASE)
_LOGISTICS_RE = re.compile(r"物流|快递|没到|运输|派送|签收", re.IGNORECASE)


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


def simulate_agent_message(request: AgentMessageRequest) -> AgentMessageResponse:
    message = request.message.strip()
    amount = _extract_amount(message)
    intent = _classify_intent(message)
    high_risk = bool(_HIGH_RISK_RE.search(message)) or (amount is not None and amount > 500)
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

    if requires_approval:
        reply = (
            f"我已识别为 {intent}，金额 {amount if amount is not None else '未知'} 元或风险信号超过自动处理边界。"
            "超过 500 元或高风险场景不能自动执行，我会生成 HITL Approval 并转人工确认。"
        )
    elif intent == "refund_request":
        reply = (
            f"我已识别为低风险退款请求，金额 {amount if amount is not None else '未提供'} 元。"
            "下一步会查询订单、支付状态和政策，获得用户确认后才进入工具执行候选。"
        )
    else:
        reply = "我会先使用只读工具查询订单、物流和政策信息，不会执行退款、改地址、发券等高风险动作。"

    trace_steps = [
        TraceStep(name="Input Guardrail", status="passed", detail="已脱敏手机号、地址；检查提示词注入和威胁/法律风险"),
        TraceStep(name="Intent Classify", status=intent, detail=f"根据用户输入识别为 {intent}"),
        TraceStep(name="Memory Load", status="scoped", detail="只注入订单摘要、会员等级和已验证工具结果"),
        TraceStep(name="RAG Retrieval", status="hit", detail="售后退款政策 v2026.06、物流异常规则、补偿边界"),
        TraceStep(
            name="Tool Runtime",
            status=tool_status,
            detail="approval? 未通过，阻断执行并创建审批单" if requires_approval else "registered / allowed / valid args 均通过",
        ),
        TraceStep(name="Output Guardrail", status="passed", detail="检查 PII 泄漏、越权承诺和政策冲突"),
    ]

    return AgentMessageResponse(
        conversation_id=request.conversation_id,
        reply=reply,
        intent=intent,
        risk=risk,
        amount=amount,
        requires_approval=requires_approval,
        approval_status=approval_status,
        tool_status=tool_status,
        audit_event=AuditEventSummary(action=audit_action, actor="agent", detail=f"intent={intent}; risk={risk}"),
        trace_steps=trace_steps,
    )