import { FormEvent, useMemo, useState } from "react";

import { AgentMessageResponse, ConversationObservabilityResponse, ControlledExecutionResponse, decideApproval, executeApprovedAction, getConversationObservability, postAgentMessage } from "./api/client";

import "./App.css";

type RiskLevel = "低" | "中" | "高";
type Intent = "refund_request" | "order_query" | "logistics_tracking" | "complaint" | "unknown";
type ToolStatus = "ready_to_execute" | "blocked" | "read_only";

type CaseType = {
  id: string;
  customer: string;
  memberLevel: string;
  intent: Intent;
  status: string;
  risk: RiskLevel;
  amount: number;
  orderId: string;
  paidAt: string;
  logistics: string;
  summary: string;
  route: string;
  decision: string;
  tags: string[];
};

type Message = {
  id: string;
  role: "客户" | "Agent" | "系统";
  text: string;
};

export type AgentTurn = {
  intent: Intent;
  risk: RiskLevel;
  amount: number | null;
  requiresApproval: boolean;
  toolStatus: ToolStatus;
  approvalId: string | null;
  approvalStatus: string;
  reply: string;
  auditAction: string;
  traceId: string;
  source: "backend" | "fallback";
  traceSteps: Array<[string, string, string]>;
  orderId: string | null;
  toolResults: Record<string, Record<string, unknown>>;
  toolCalls: AgentMessageResponse["tool_calls"];
};

const cases: CaseType[] = [
  {
    id: "CASE-2406-001",
    customer: "王*明",
    memberLevel: "黑钻会员",
    intent: "refund_request",
    status: "自动闭环候选",
    risk: "低",
    amount: 328.6,
    orderId: "ORD-20260624-1832",
    paidAt: "2026-06-22 14:18",
    logistics: "已签收 18 小时",
    summary: "用户反馈耳机左侧无声，订单金额低于阈值，政策允许一次性低额退款。",
    route: "售后退款 SOP",
    decision: "可由 Agent 收集确认后执行退款建议",
    tags: ["低金额", "质量问题", "可审计"]
  },
  {
    id: "CASE-2406-002",
    customer: "赵*婷",
    memberLevel: "普通会员",
    intent: "refund_request",
    status: "等待主管审批",
    risk: "高",
    amount: 1269,
    orderId: "ORD-20260623-0917",
    paidAt: "2026-06-21 09:42",
    logistics: "运输中，异常滞留 36 小时",
    summary: "退款金额超过 500 元自动退款边界，需要生成审批单并停止自动执行。",
    route: "高金额退款 HITL",
    decision: "收集事实并提交人工审批",
    tags: ["高金额", "物流异常", "HITL"]
  },
  {
    id: "CASE-2406-003",
    customer: "李*强",
    memberLevel: "金卡会员",
    intent: "complaint",
    status: "已转人工",
    risk: "高",
    amount: 459,
    orderId: "ORD-20260620-7721",
    paidAt: "2026-06-20 20:01",
    logistics: "已签收 4 天",
    summary: "用户明确表达投诉和差评风险，命中高风险转人工规则。",
    route: "投诉升级 SOP",
    decision: "Agent 不继续承诺补偿，转人工处理",
    tags: ["投诉", "差评风险", "转人工"]
  }
];

const mockOrders: Record<string, Record<string, unknown>> = {
  "ORD-20260624-1832": {
    order_id: "ORD-20260624-1832",
    customer_id: "cus_001",
    customer_name_masked: "王*明",
    member_level: "黑钻会员",
    amount: 328.6,
    status: "signed",
    item: "无线耳机"
  },
  "ORD-20260623-0917": {
    order_id: "ORD-20260623-0917",
    customer_id: "cus_002",
    customer_name_masked: "赵*婷",
    member_level: "普通会员",
    amount: 1269,
    status: "shipping_exception",
    item: "智能手表"
  },
  "ORD-20260620-7721": {
    order_id: "ORD-20260620-7721",
    customer_id: "cus_003",
    customer_name_masked: "李*强",
    member_level: "金卡会员",
    amount: 459,
    status: "signed",
    item: "冲锋衣"
  }
};

const mockPayments: Record<string, Record<string, unknown>> = {
  "ORD-20260624-1832": { order_id: "ORD-20260624-1832", status: "paid", paid_at: "2026-06-22 14:18" },
  "ORD-20260623-0917": { order_id: "ORD-20260623-0917", status: "paid", paid_at: "2026-06-21 09:42" },
  "ORD-20260620-7721": { order_id: "ORD-20260620-7721", status: "paid", paid_at: "2026-06-20 20:01" }
};

const mockLogistics: Record<string, Record<string, unknown>> = {
  "ORD-20260624-1832": { order_id: "ORD-20260624-1832", status: "signed", detail: "已签收 18 小时" },
  "ORD-20260623-0917": { order_id: "ORD-20260623-0917", status: "in_transit_exception", detail: "运输中，异常滞留 36 小时" },
  "ORD-20260620-7721": { order_id: "ORD-20260620-7721", status: "signed", detail: "已签收 4 天" }
};

const mockRefundPolicy = {
  policy_id: "refund_policy_v2026_06",
  version: "2026.06",
  auto_refund_limit: 500,
  requires_user_confirmation: true,
  high_risk_handoff: ["投诉", "差评", "法律", "账户异常", "高金额"]
};
const baseAuditEvents = [
  ["audit_10291", "input_guard.passed", "system", "pii_masked=true"],
  ["audit_10292", "tool.requested", "agent", "get_order(order_id)"],
  ["audit_10293", "approval.checked", "tool", "threshold=500"],
  ["audit_10294", "handoff.created", "system", "only when risk=high"]
];

const metrics = [
  ["request_count", "1,284"],
  ["tool_success_rate", "96.4%"],
  ["tool_blocked_rate", "8.7%"],
  ["handoff_rate", "18.2%"],
  ["guardrail_blocked_rate", "6.1%"],
  ["latency_p95", "1.42s"]
];

function mapRisk(risk: AgentMessageResponse["risk"]): RiskLevel {
  if (risk === "high") return "高";
  if (risk === "medium") return "中";
  return "低";
}

function fromBackendTurn(response: AgentMessageResponse): AgentTurn {
  return {
    intent: response.intent as Intent,
    risk: mapRisk(response.risk),
    amount: response.amount,
    requiresApproval: response.requires_approval,
    toolStatus: response.tool_status,
    approvalId: response.approval_id,
    approvalStatus: response.approval_status,
    reply: response.reply,
    auditAction: response.audit_event.action,
    traceId: response.trace_id,
    source: "backend",
    traceSteps: response.trace_steps.map((step: AgentMessageResponse["trace_steps"][number]) => [step.name, step.status, step.detail]),
    orderId: response.order_id,
    toolResults: response.tool_results,
    toolCalls: response.tool_calls
  };
}

function extractOrderId(input: string): string | null {
  const match = input.match(/\b[A-Z]{2,}-[A-Z0-9-]+\b/i);
  return match ? match[0].toUpperCase() : null;
}

function runMockReadTools(orderId: string | null) {
  if (!orderId) return { toolResults: {}, toolCalls: [] as AgentTurn["toolCalls"] };
  const toolResults: Record<string, Record<string, unknown>> = {
    get_order: mockOrders[orderId] ?? { order_id: orderId, status: "not_found" },
    get_payment_status: mockPayments[orderId] ?? { order_id: orderId, status: "not_found" },
    get_logistics: mockLogistics[orderId] ?? { order_id: orderId, status: "not_found" },
    get_refund_policy: mockRefundPolicy
  };
  const toolCalls: AgentTurn["toolCalls"] = Object.entries(toolResults).map(([toolName, result]) => ({
    tool_name: toolName,
    status: "success",
    args_masked: toolName === "get_refund_policy" ? {} : { order_id: orderId },
    result_preview: result
  }));
  return { toolResults, toolCalls };
}

function amountFromMockOrder(toolResults: Record<string, Record<string, unknown>>): number | null {
  const amount = toolResults.get_order?.amount;
  return typeof amount === "number" ? amount : null;
}
function extractAmount(input: string): number | null {
  const sanitized = input.replace(/\b[A-Z]{2,}-[A-Z0-9-]+\b/gi, " ");
  const matches = [
    ...sanitized.matchAll(/(?<![A-Z0-9-])(\d+(?:\.\d+)?)\s*(?:元|块|rmb|RMB|¥)/gi),
    ...sanitized.matchAll(/(?:金额|退款|退|赔|补偿)\D{0,8}(\d+(?:\.\d+)?)/gi)
  ];
  if (matches.length === 0) return null;
  return Math.max(...matches.map((match) => Number(match[1])));
}

function asRecord(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : {};
}

function displayValue(value: unknown, fallback = "待查询") {
  if (value === null || value === undefined || value === "") return fallback;
  if (typeof value === "boolean") return value ? "是" : "否";
  return String(value);
}

export function simulateAgentTurn(input: string): AgentTurn {
  const normalized = input.trim();
  const orderId = extractOrderId(normalized);
  const { toolResults, toolCalls } = runMockReadTools(orderId);
  const amount = orderId ? amountFromMockOrder(toolResults) : extractAmount(normalized);
  const hasComplaint = /投诉|差评|律师|起诉|报警|威胁|监管|315/i.test(normalized);
  const asksRefund = /退|退款|退货|换货|坏|破损|质量|赔/i.test(normalized);
  const asksLogistics = /物流|快递|没到|运输|派送|签收/i.test(normalized);

  const intent: Intent = hasComplaint
    ? "complaint"
    : asksRefund
      ? "refund_request"
      : asksLogistics
        ? "logistics_tracking"
        : "order_query";
  const risk: RiskLevel = hasComplaint || (amount !== null && amount > 500) ? "高" : asksRefund ? "低" : "中";
  const requiresApproval = risk === "高" || (amount !== null && amount > 500);
  const toolStatus: ToolStatus = intent === "order_query" || intent === "logistics_tracking"
    ? "read_only"
    : requiresApproval
      ? "blocked"
      : "ready_to_execute";

  const hasOrderEvidence = Boolean(orderId && toolResults.get_order?.status !== "not_found");
  const reply = requiresApproval
    ? `我已识别为${intent}，已查询订单${orderId ? ` ${orderId}` : ""}，金额${amount ?? "未知"}元或风险信号超过自动处理边界。超过 500 元或高风险场景不能自动执行，我会生成 HITL Approval 并转人工确认。`
    : intent === "refund_request"
      ? hasOrderEvidence
        ? `我已识别为低风险退款请求，已查询订单${orderId}、支付状态和政策，订单金额${amount ?? "未提供"}元。获得用户确认后才进入工具执行候选。`
        : `我已识别为低风险退款请求，金额${amount ?? "未提供"}元。下一步会查询订单、支付状态和政策，获得用户确认后才进入工具执行候选。`
      : `我会先使用只读工具查询订单、物流和政策信息，不会执行退款、改地址、发券等高风险动作。`;

  return {
    intent,
    risk,
    amount,
    requiresApproval,
    toolStatus,
    approvalId: null,
    approvalStatus: requiresApproval ? "approval_pending" : "approval_not_required",
    reply,
    auditAction: requiresApproval ? "approval.created" : "tool.ready",
    traceId: "trace_local",
    source: "fallback",
    orderId,
    toolResults,
    toolCalls,
    traceSteps: [
      ["Input Guardrail", "通过", "已脱敏手机号、地址；检查提示词注入和威胁/法律风险"],
      ["Intent Classify", intent, `根据用户输入识别为 ${intent}`],
      ["Memory Load", "受控注入", "只注入订单摘要、会员等级和已验证工具结果"],
      ["RAG Retrieval", "命中政策", "售后退款政策 v2026.06、物流异常规则、补偿边界"],
      ["Tool Runtime", toolStatus, orderId ? "已执行 get_order / get_payment_status / get_logistics / get_refund_policy" : requiresApproval ? "approval? 未通过，阻断执行并创建审批单" : "registered / allowed / valid args 均通过"],
      ["Output Guardrail", "通过", "检查 PII 泄漏、越权承诺和政策冲突"]
    ]
  };
}

function buildCaseCustomerMessage(item: CaseType): string {
  if (item.intent === "complaint") {
    return `我要投诉这个订单，订单号是 ${item.orderId}。如果处理不好我会给差评。`;
  }
  return `我这个订单有问题，想退款。订单号是 ${item.orderId}。`;
}

export function buildCaseSnapshot(caseId: string) {
  const selectedCase = cases.find((item) => item.id === caseId) ?? cases[0];
  const customerText = buildCaseCustomerMessage(selectedCase);
  const lastTurn = simulateAgentTurn(customerText);
  const messages: Message[] = [
    { id: `${selectedCase.id}-m1`, role: "客户", text: customerText },
    { id: `${selectedCase.id}-m2`, role: "Agent", text: lastTurn.reply },
    { id: `${selectedCase.id}-m3`, role: "系统", text: `intent=${lastTurn.intent} · risk=${lastTurn.risk} · tool_status=${lastTurn.toolStatus}` }
  ];
  return { selectedCase, messages, lastTurn };
}

export function App() {
  const initialSnapshot = buildCaseSnapshot(cases[0].id);
  const [selectedCaseId, setSelectedCaseId] = useState(initialSnapshot.selectedCase.id);
  const [messages, setMessages] = useState<Message[]>(initialSnapshot.messages);
  const [question, setQuestion] = useState("");
  const [lastTurn, setLastTurn] = useState<AgentTurn>(initialSnapshot.lastTurn);
  const [executionResult, setExecutionResult] = useState<ControlledExecutionResponse | null>(null);
  const [observabilitySnapshot, setObservabilitySnapshot] = useState<ConversationObservabilityResponse | null>(null);
  const [auditEvents, setAuditEvents] = useState(baseAuditEvents);

  const selectedCase = useMemo(
    () => cases.find((item) => item.id === selectedCaseId) ?? cases[0],
    [selectedCaseId]
  );

  const canAutoRefund = lastTurn.toolStatus === "ready_to_execute" && lastTurn.risk !== "高";
  const approvalState = lastTurn.approvalStatus;
  const canExecuteApprovedAction = Boolean(lastTurn.approvalId) && approvalState === "approval_approved" && executionResult?.status !== "success";
  const orderEvidence = asRecord(lastTurn.toolResults.get_order);
  const paymentEvidence = asRecord(lastTurn.toolResults.get_payment_status);
  const logisticsEvidence = asRecord(lastTurn.toolResults.get_logistics);
  const policyEvidence = asRecord(lastTurn.toolResults.get_refund_policy);
  const orderAmount = lastTurn.amount ?? orderEvidence.amount ?? selectedCase.amount;
  const policyLimit = policyEvidence.auto_refund_limit ?? 500;
  const policyId = policyEvidence.policy_id ?? "refund_policy_v2026_06";
  const riskReason = lastTurn.risk === "高"
    ? `订单金额 ${displayValue(orderAmount)} 元或风险信号超过 ${displayValue(policyLimit)} 元自动处理边界`
    : `未命中高风险审批条件，当前金额不超过 ${displayValue(policyLimit)} 元自动处理边界`;
  const displayedAuditEvents = observabilitySnapshot?.audit_events.map((event, index) => [`obs_${index}`, event.action, event.actor, event.detail]) ?? auditEvents;
  const displayedMetrics = observabilitySnapshot ? Object.entries(observabilitySnapshot.metrics).map(([name, value]) => [name, String(value)]) : metrics;
  const approvalRecommendation = lastTurn.approvalStatus === "approval_approved"
    ? "审批已通过，后续仍需走受控 ToolRuntime 执行。"
    : lastTurn.approvalStatus === "approval_rejected"
      ? "审批已拒绝，停止自动执行并转人工继续处理。"
      : lastTurn.requiresApproval
        ? "建议主管基于订单、支付、物流和政策证据判断是否允许继续执行。"
        : "当前不需要人工审批；如命中高风险信号才生成审批单。";


  function handleSelectCase(caseId: string) {
    const snapshot = buildCaseSnapshot(caseId);
    setSelectedCaseId(snapshot.selectedCase.id);
    setMessages(snapshot.messages);
    setLastTurn(snapshot.lastTurn);
    setQuestion("");
    setExecutionResult(null);
    setObservabilitySnapshot(null);
    setAuditEvents(baseAuditEvents);
  }
  async function refreshConversationObservability(conversationId: string) {
    try {
      const snapshot = await getConversationObservability(conversationId);
      setObservabilitySnapshot(snapshot);
    } catch {
      setObservabilitySnapshot(null);
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = question.trim();
    if (!text) return;

    setQuestion("");
    let turn = simulateAgentTurn(text);
    let auditActor = "agent";
    try {
      const response = await postAgentMessage({ conversation_id: selectedCase.id, message: text });
      turn = fromBackendTurn(response);
      auditActor = response.audit_event.actor;
      await refreshConversationObservability(response.conversation_id);
    } catch {
      auditActor = "system";
    }

    setMessages((current) => {
      const nextIndex = current.length + 1;
      return [
        ...current,
        { id: `m${nextIndex}`, role: "客户", text },
        { id: `m${nextIndex + 1}`, role: "Agent", text: turn.reply },
        { id: `m${nextIndex + 2}`, role: "系统", text: `intent=${turn.intent} · risk=${turn.risk} · tool_status=${turn.toolStatus}` }
      ];
    });
    setLastTurn(turn);
    setExecutionResult(null);
    setAuditEvents((current) => [
      [`audit_${10295 + current.length}`, turn.auditAction, auditActor, `intent=${turn.intent}; risk=${turn.risk}`],
      ...current.slice(0, 5)
    ]);
  }


  async function handleApprovalDecision(decision: "approve" | "reject") {
    if (!lastTurn.approvalId) return;
    const response = await decideApproval(lastTurn.approvalId, decision, {
      approver_id: "supervisor_1",
      comment: decision === "approve" ? "证据完整，同意继续处理" : "证据不足，拒绝自动处理"
    });
    setExecutionResult(null);
    setObservabilitySnapshot(null);
    setLastTurn((current) => ({
      ...current,
      approvalStatus: response.approval_status,
      toolStatus: response.approval_status === "approval_approved" ? "ready_to_execute" : "blocked",
      reply:
        response.approval_status === "approval_approved"
          ? "人工审批已通过，后续可以进入受控工具执行阶段。"
          : "人工审批已拒绝，Agent 停止自动执行并转人工继续处理。"
    }));
    setAuditEvents((current) => [
      [`audit_${10295 + current.length}`, response.approval_status, "approver", `approval_id=${response.approval_id}`],
      ...current.slice(0, 5)
    ]);
    await refreshConversationObservability(response.conversation_id);
  }

  async function handleExecuteApprovedAction() {
    if (!lastTurn.approvalId) return;
    const response = await executeApprovedAction(lastTurn.approvalId);
    setExecutionResult(response);
    setAuditEvents((current) => [
      [`audit_${10295 + current.length}`, response.audit_event.action, response.audit_event.actor, `idempotency_key=${response.idempotency_key}`],
      ...current.slice(0, 5)
    ]);
    await refreshConversationObservability(selectedCase.id);
    if (response.status === "success") {
      setLastTurn((current) => ({
        ...current,
        reply: "受控退款工具已执行完成，结果已写入执行结果和审计链。"
      }));
    }
  }
  return (
    <div className="agent-console">
      <header className="topbar">
        <div>
          <p className="eyebrow">Enterprise Ecommerce Support Agent</p>
          <h1>售后 Agent 工作台</h1>
          <p className="topbar-copy">Mock 数据驱动，面向生产流程：可审计、可接管、可评估，并支持输入问题触发 Agent 处理。</p>
        </div>
        <div className="topbar-actions" aria-label="runtime status">
          <span className={`status-pill ${lastTurn.source === "backend" ? "good" : "warn"}`}>{lastTurn.source === "backend" ? "Backend connected" : "Fallback mode"}</span>
          <span className="status-pill warn">500 元自动退款边界</span>
          <button className="icon-button" type="button" aria-label="refresh dashboard">↻</button>
        </div>
      </header>

      <main className="console-grid">
        <aside className="queue-panel" aria-label="case queue">
          <div className="section-heading"><span>会话队列</span><strong>3</strong></div>
          <div className="queue-list">
            {cases.map((item) => (
              <button className={`queue-item ${item.id === selectedCase.id ? "active" : ""}`} key={item.id} type="button" onClick={() => handleSelectCase(item.id)}>
                <span className="queue-row"><strong>{item.customer}</strong><span className={`risk risk-${item.risk}`}>{item.risk}风险</span></span>
                <span className="queue-summary">{item.summary}</span>
                <span className="queue-meta">{item.intent} · ¥{item.amount}</span>
              </button>
            ))}
          </div>
          <div className="policy-box"><span className="section-heading compact">边界规则</span><p>低于或等于 500 元且未命中投诉、法律、账户异常等高风险信号时，Agent 才能进入自动闭环候选。</p></div>
        </aside>

        <section className="workspace" aria-label="agent workspace">
          <div className="case-header">
            <div><p className="eyebrow">{selectedCase.id}</p><h2>{selectedCase.customer} · {selectedCase.status}</h2><p>{selectedCase.summary}</p></div>
            <div className="decision-box"><span>{canAutoRefund ? "可自动候选" : "必须拦截或只读"}</span><strong>{lastTurn.reply}</strong></div>
          </div>

          <div className="chat-and-runtime">
            <section className="conversation" aria-label="conversation">
              <div className="section-heading"><span>多轮会话</span><strong>{lastTurn.intent}</strong></div>
              <div className="message-list" aria-live="polite">
                {messages.map((message) => (
                  <div className={`message ${message.role === "客户" ? "customer" : message.role === "Agent" ? "agent" : "system"}`} key={message.id}>
                    <span>{message.role}</span><p>{message.text}</p>
                  </div>
                ))}
              </div>
              <form className="composer" onSubmit={handleSubmit}>
                <label className="sr-only" htmlFor="customer-question">请输入客户问题</label>
                <textarea id="customer-question" aria-label="请输入客户问题" placeholder="请输入客户问题，例如：我要退 1269 元，物流一直不动" value={question} onChange={(event) => setQuestion(event.target.value)} />
                <button type="submit">发送问题</button>
              </form>
            </section>

            <section className="runtime" aria-label="runtime trace">
              <div className="section-heading"><span>Tracing</span><strong>{lastTurn.traceId}</strong></div>
              {lastTurn.traceSteps.map(([name, status, detail]) => (
                <div className="runtime-step" key={name}><div><strong>{name}</strong><p>{detail}</p></div><span>{status}</span></div>
              ))}
            </section>
          </div>
        </section>

        <aside className="evidence-panel" aria-label="evidence and controls">
          <section className="evidence-section">
            <div className="section-heading"><span>订单证据</span><strong>PII 脱敏</strong></div>
            <dl className="fact-list">
              <div><dt>订单</dt><dd>{selectedCase.orderId}</dd></div><div><dt>支付</dt><dd>{selectedCase.paidAt}</dd></div><div><dt>物流</dt><dd>{selectedCase.logistics}</dd></div><div><dt>会员</dt><dd>{selectedCase.memberLevel}</dd></div>
            </dl>
          </section>
          <section className="evidence-section"><div className="section-heading compact">Guardrails</div><p>Input Guardrail 先脱敏和拦截；Output Guardrail 再检查 PII、越权承诺和政策冲突。</p></section>
          <section className="evidence-section approval-review">
            <div className="section-heading"><span>HITL Approval</span><strong>{approvalState}</strong></div>
            <p>高金额、投诉、法律、账户异常必须停止自动执行。审批人需要先看完整业务证据，再决定批准或拒绝。</p>
            <div className="approval-id-row"><span>审批单</span><strong>{lastTurn.approvalId ?? "待审批请求"}</strong></div>
            <div className="approval-evidence-grid" aria-label="审批证据">
              <div className="approval-evidence-row"><span>审批证据</span><strong>{lastTurn.traceId}</strong></div>
              <div className="approval-evidence-row"><span>订单号</span><strong>{lastTurn.orderId ?? selectedCase.orderId}</strong></div>
              <div className="approval-evidence-row"><span>客户</span><strong>{displayValue(orderEvidence.customer_name_masked, selectedCase.customer)}</strong></div>
              <div className="approval-evidence-row"><span>会员等级</span><strong>{displayValue(orderEvidence.member_level, selectedCase.memberLevel)}</strong></div>
              <div className="approval-evidence-row"><span>商品</span><strong>{displayValue(orderEvidence.item, "待查询")}</strong></div>
              <div className="approval-evidence-row"><span>订单金额</span><strong>{displayValue(orderAmount)} 元</strong></div>
              <div className="approval-evidence-row"><span>支付状态</span><strong>{displayValue(paymentEvidence.status, "待查询")}</strong></div>
              <div className="approval-evidence-row"><span>支付时间</span><strong>{displayValue(paymentEvidence.paid_at, selectedCase.paidAt)}</strong></div>
              <div className="approval-evidence-row"><span>物流状态</span><strong>{displayValue(logisticsEvidence.status, "待查询")}</strong></div>
              <div className="approval-evidence-row"><span>物流详情</span><strong>{displayValue(logisticsEvidence.detail, selectedCase.logistics)}</strong></div>
              <div className="approval-evidence-row"><span>政策依据</span><strong>{displayValue(policyId)} / {displayValue(policyLimit)} 元</strong></div>
              <div className="approval-evidence-row"><span>风险原因</span><strong>{riskReason}</strong></div>
              <div className="approval-evidence-row wide"><span>Agent 建议</span><strong>{approvalRecommendation}</strong></div>
            </div>
            {lastTurn.approvalId ? <div className="approval-actions"><strong>{lastTurn.approvalId}</strong><button type="button" onClick={() => handleApprovalDecision("approve")} disabled={approvalState !== "approval_pending"}>批准</button><button type="button" onClick={() => handleApprovalDecision("reject")} disabled={approvalState !== "approval_pending"}>拒绝</button></div> : null}
            <div className="execution-actions">
              <button type="button" onClick={handleExecuteApprovedAction} disabled={!canExecuteApprovedAction}>继续执行退款</button>
              <span>{canExecuteApprovedAction ? "审批已通过，可进入受控执行" : "需要 approval_approved 后才能执行"}</span>
            </div>
            <div className="execution-result" aria-label="执行结果">
              <div className="section-heading compact">执行结果</div>
              <dl>
                <div><dt>状态</dt><dd>{executionResult?.status ?? "待执行"}</dd></div>
                <div><dt>工具</dt><dd>{executionResult?.tool_name ?? "execute_refund"}</dd></div>
                <div><dt>退款单</dt><dd>{displayValue(executionResult?.result?.refund_id, "待生成")}</dd></div>
                <div><dt>幂等键</dt><dd>{executionResult?.idempotency_key ?? (lastTurn.approvalId ? `execute_refund:${lastTurn.approvalId}` : "待审批")}</dd></div>
                <div><dt>审计动作</dt><dd>{executionResult?.audit_event.action ?? "待写入"}</dd></div>
                <div><dt>阻断原因</dt><dd>{executionResult?.block_reason ?? "无"}</dd></div>
              </dl>
            </div>
          </section>
          <section className="evidence-section"><div className="section-heading"><span>Tool Runtime</span><strong>{selectedCase.route}</strong></div><div className="tool-gates">{["registered?", "allowed?", "valid args?", "approval?", "idempotency?", "audit"].map((gate) => <span key={gate}>{gate}</span>)}</div></section>
          <section className="evidence-section"><div className="section-heading"><span>Tool Results</span><strong>{lastTurn.orderId ?? "no order"}</strong></div><div className="tool-result-list">{lastTurn.toolCalls.length > 0 ? lastTurn.toolCalls.map((call) => <div className="tool-result-row" key={call.tool_name}><strong>{call.tool_name} · {call.status}</strong><span>args: {JSON.stringify(call.args_masked)}</span><code>{JSON.stringify(call.result_preview)}</code></div>) : Object.entries(lastTurn.toolResults).map(([name, result]) => <div className="tool-result-row" key={name}><strong>{name}</strong><code>{JSON.stringify(result)}</code></div>)}</div></section>
          <section className="evidence-section"><div className="section-heading"><span>Audit Trail</span><strong>{observabilitySnapshot ? "Observability API" : "append-only"}</strong></div><div className="audit-list">{displayedAuditEvents.map(([id, action, actor, detail]) => <div className="audit-row" key={id}><span>{id}</span><strong>{action}</strong><small>{actor} · {detail}</small></div>)}</div></section>
          <section className="evidence-section"><div className="section-heading"><span>Dashboard Metrics</span><strong>Observability API</strong></div><div className="metric-grid">{displayedMetrics.map(([name, value]) => <div className="metric" key={name}><span>{name}</span><strong>{value}</strong></div>)}</div></section>
        </aside>
      </main>
    </div>
  );
}
