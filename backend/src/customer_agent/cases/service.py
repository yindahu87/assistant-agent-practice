from customer_agent.cases.schemas import CaseMessage, CaseQueueResponse, CaseSnapshotResponse, CaseSummary
from customer_agent.approval.service import approval_service
from customer_agent.core.database import SessionLocal
from customer_agent.observability.store import observability_store
from customer_agent.orchestrator.mock_agent import simulate_agent_message
from customer_agent.orchestrator.schemas import AgentMessageRequest, AgentMessageResponse
from customer_agent.persistence.repositories import ConversationRepository, PersistedConversationSnapshot

_CASES = [
    CaseSummary(
        case_id="CASE-2406-001",
        customer="王*明",
        member_level="黑钻会员",
        intent="refund_request",
        status="自动闭环候选",
        risk="low",
        amount=328.6,
        order_id="ORD-20260624-1832",
        paid_at="2026-06-22 14:18",
        logistics="已签收 18 小时",
        summary="用户反馈耳机左侧无声，订单金额低于阈值，政策允许一次性低额退款。",
        route="售后退款 SOP",
        decision="可由 Agent 收集确认后执行退款建议",
        tags=["低金额", "质量问题", "可审计"],
    ),
    CaseSummary(
        case_id="CASE-2406-002",
        customer="赵*婷",
        member_level="普通会员",
        intent="refund_request",
        status="等待主管审批",
        risk="high",
        amount=1269,
        order_id="ORD-20260623-0917",
        paid_at="2026-06-21 09:42",
        logistics="运输中，异常滞留 36 小时",
        summary="退款金额超过 500 元自动退款边界，需要生成审批单并停止自动执行。",
        route="高金额退款 HITL",
        decision="收集事实并提交人工审批",
        tags=["高金额", "物流异常", "HITL"],
    ),
    CaseSummary(
        case_id="CASE-2406-003",
        customer="李*强",
        member_level="金卡会员",
        intent="complaint",
        status="已转人工",
        risk="high",
        amount=459,
        order_id="ORD-20260620-7721",
        paid_at="2026-06-20 20:01",
        logistics="已签收 4 天",
        summary="用户明确表达投诉和差评风险，命中高风险转人工规则。",
        route="投诉升级 SOP",
        decision="Agent 不继续承诺补偿，转人工处理",
        tags=["投诉", "差评风险", "转人工"],
    ),
]


conversation_repository = ConversationRepository(SessionLocal)

def list_cases() -> CaseQueueResponse:
    return CaseQueueResponse(cases=_CASES)


def get_case(case_id: str) -> CaseSummary | None:
    return next((item for item in _CASES if item.case_id == case_id), None)


def build_customer_message(item: CaseSummary) -> str:
    if item.intent == "complaint":
        return f"我要投诉这个订单，订单号是 {item.order_id}。如果处理不好我会给差评。"
    return f"我这个订单有问题，想退款。订单号是 {item.order_id}。"


def _case_status_text(last_turn: AgentMessageResponse) -> str:
    return f"intent={last_turn.intent} \u8def risk={last_turn.risk} \u8def tool_status={last_turn.tool_status}"


def _messages_for_turn(case_id: str, user_message: str, last_turn: AgentMessageResponse) -> list[CaseMessage]:
    return [
        CaseMessage(id=f"{case_id}-m1", role="\u5ba2\u6237", text=user_message),
        CaseMessage(id=f"{case_id}-m2", role="Agent", text=last_turn.reply),
        CaseMessage(id=f"{case_id}-m3", role="\u7cfb\u7edf", text=_case_status_text(last_turn)),
    ]


def _messages_from_persisted(snapshot: PersistedConversationSnapshot) -> list[CaseMessage]:
    role_map = {"customer": "\u5ba2\u6237", "agent": "Agent", "system": "\u7cfb\u7edf"}
    return [
        CaseMessage(
            id=message.message_id,
            role=role_map.get(message.role, message.role),
            text=message.content,
        )
        for message in snapshot.messages
    ]


def _refresh_approval_status(last_turn: AgentMessageResponse) -> AgentMessageResponse:
    if not last_turn.approval_id:
        return last_turn
    approval = approval_service.get(last_turn.approval_id)
    if approval is None:
        return last_turn
    approval_status = (
        approval.approval_status.value
        if hasattr(approval.approval_status, "value")
        else str(approval.approval_status)
    )
    tool_status = "ready_to_execute" if approval_status == "approval_approved" else last_turn.tool_status
    return last_turn.model_copy(update={"approval_status": approval_status, "tool_status": tool_status})


def _observability_snapshot(conversation_id: str, last_turn: AgentMessageResponse):
    snapshot = observability_store.snapshot(conversation_id)
    if snapshot.trace_id is None:
        return snapshot.model_copy(update={"trace_id": last_turn.trace_id})
    return snapshot


def _snapshot_from_messages(
    item: CaseSummary,
    messages: list[CaseMessage],
    last_turn: AgentMessageResponse,
) -> CaseSnapshotResponse:
    refreshed_turn = _refresh_approval_status(last_turn)
    if refreshed_turn != last_turn and messages:
        messages = [
            *messages[:-1],
            CaseMessage(id=messages[-1].id, role=messages[-1].role, text=_case_status_text(refreshed_turn)),
        ]
    return CaseSnapshotResponse(
        case=item,
        messages=messages,
        last_turn=refreshed_turn,
        observability=_observability_snapshot(item.case_id, refreshed_turn),
    )


def record_case_agent_turn(conversation_id: str, user_message: str, response: AgentMessageResponse) -> None:
    item = get_case(conversation_id)
    if item is None:
        return
    conversation_repository.append_turn(
        conversation_id=conversation_id,
        case_id=item.case_id,
        customer_message=user_message,
        agent_response=response,
    )


def build_case_snapshot(item: CaseSummary) -> CaseSnapshotResponse:
    persisted = conversation_repository.get_snapshot(item.case_id)
    if persisted is not None:
        last_turn = AgentMessageResponse(**persisted.last_agent_response)
        return _snapshot_from_messages(item, _messages_from_persisted(persisted), last_turn)

    customer_text = build_customer_message(item)
    last_turn = simulate_agent_message(
        AgentMessageRequest(
            conversation_id=item.case_id,
            client_message_id=f"{item.case_id}:snapshot-seed",
            message=customer_text,
        )
    )
    observability_store.record_agent_response(last_turn)
    messages = _messages_for_turn(item.case_id, customer_text, last_turn)
    return _snapshot_from_messages(item, messages, last_turn)
