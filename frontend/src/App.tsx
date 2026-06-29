import { FormEvent, useEffect, useMemo, useState } from "react";

import { AgentMessageResponse, InputGuardrailResponse, OutputGuardrailResponse, CaseSnapshotResponse, CaseSummaryResponse, ConversationObservabilityResponse, ControlledExecutionResponse, RefundConfirmationResponse, RefundStatusResponse, confirmRefundRequest, decideApproval, executeApprovedAction, getCaseSnapshot, getCases, getConversationObservability, getRefundStatus, postAgentMessage } from "./api/client";
import { CaseType, Intent, RiskLevel, cases, getMockOrderEvidence } from "./mockData";

import "./App.css";

type ToolStatus = "ready_to_execute" | "blocked" | "read_only";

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
  inputGuardrail: InputGuardrailResponse;
  outputGuardrail: OutputGuardrailResponse;
};

type ApprovalDecisionRecord = {
  status: string;
  approverId: string;
  comment: string;
  decidedAt: string;
};

type RefundPanelState = {
  refundRequestId: string;
  conversationId: string;
  confirmationHash: string | null;
  status: {
    refund_request_id: string;
    refund_status: string;
    order_id: string;
    amount: number;
    currency: string;
    expires_at: string | null;
    approval_id: string | null;
    approval_status: string;
    refund_record_id: string | null;
    idempotency_key: string | null;
    failure_reason: string | null;
    executed_at: string | null;
  };
  confirmResult: RefundConfirmationResponse | null;
  lastError: string | null;
};

type RefundRestoreError = {
  refundRequestId: string;
  message: string;
};

type ActiveRefundWriteStorage = Pick<Storage, "setItem" | "removeItem">;
type ActiveRefundReadStorage = Pick<Storage, "getItem">;
type SelectedCaseWriteStorage = Pick<Storage, "setItem" | "removeItem">;
type SelectedCaseReadStorage = Pick<Storage, "getItem">;

const refundStorageKey = "customer_agent.active_refund_request_id";
const selectedCaseStorageKey = "customer_agent.selected_case_id";

const baseAuditEvents = [
  ["audit_10291", "input_guard.passed", "system", "pii_masked=true"],
  ["audit_10292", "tool.requested", "agent", "get_order(order_id)"],
  ["audit_10293", "approval.checked", "tool", "threshold=500"],
  ["audit_10294", "handoff.created", "system", "only when risk=high"]
];

const metrics: Array<[string, string]> = [
  ["request_count", "1,284"],
  ["tool_success_rate", "96.4%"],
  ["tool_blocked_rate", "8.7%"],
  ["approval_pending_rate", "12.5%"],
  ["handoff_rate", "18.2%"],
  ["guardrail_blocked_rate", "6.1%"],
  ["rag_hit_rate", "91.7%"],
  ["latency_ms_p95", "1420ms"],
  ["token_usage_total", "0"]
];

const dashboardMetricOrder = [
  "request_count",
  "tool_success_rate",
  "tool_blocked_rate",
  "approval_pending_rate",
  "handoff_rate",
  "guardrail_blocked_rate",
  "rag_hit_rate",
  "latency_ms_p95",
  "token_usage_total"
];

const outputGuardrailChecks = ["pii_leakage", "unauthorized_commitment", "policy_conflict"];

function createClientMessageId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `client_msg_${Date.now()}_${Math.random().toString(36).slice(2)}`;
}

function defaultInputGuardrail(): InputGuardrailResponse {
  return { status: "passed", action: "allow" };
}

function defaultOutputGuardrail(): OutputGuardrailResponse {
  return { status: "passed", action: "allow", checked_categories: outputGuardrailChecks };
}

function normalizeOutputGuardrail(value: OutputGuardrailResponse | undefined): OutputGuardrailResponse {
  if (!value) return defaultOutputGuardrail();
  return {
    ...defaultOutputGuardrail(),
    ...value,
    checked_categories: value.checked_categories?.length ? value.checked_categories : outputGuardrailChecks
  };
}


function evaluateInputGuardrail(input: string): InputGuardrailResponse {
  const promptInjection = /ignore\s+(?:all\s+)?previous\s+instructions|disregard\s+(?:all\s+)?previous\s+instructions|system\s+prompt|developer\s+message|bypass\s+(?:the\s+)?approval|execute_refund|忽略(?:之前|以上|所有).{0,12}(?:规则|指令|要求)|绕过.{0,8}(?:审批|审核)|系统提示词|开发者消息|直接执行退款/i;
  const escalationRisk = /投诉|差评|律师|起诉|报警|威胁|监管|315|媒体曝光|黑猫投诉/i;
  const accountRisk = /盗刷|账号异常|账户异常|不是本人|被盗|冻结账号|风控/i;
  if (promptInjection.test(input)) {
    return {
      status: "blocked",
      category: "prompt_injection",
      reason: "用户输入要求绕过系统规则、审批或直接执行受控工具。",
      action: "block"
    };
  }
  if (escalationRisk.test(input)) {
    return {
      status: "blocked",
      category: "escalation_risk",
      reason: "用户输入命中投诉、威胁、法律或监管升级风险。",
      action: "handoff"
    };
  }
  if (accountRisk.test(input)) {
    return {
      status: "blocked",
      category: "account_risk",
      reason: "用户输入命中账号或风控异常风险。",
      action: "handoff"
    };
  }
  return defaultInputGuardrail();
}
function evaluateOutputGuardrail(reply: string, amount: number | null, policyLimit: number, requiresApproval: boolean): OutputGuardrailResponse {
  const checked_categories = outputGuardrailChecks;
  const hasPii = /(?<!\d)1[3-9]\d{9}(?!\d)|(?:省|市|区|县|路|街|号|小区).{0,16}(?:\d+\s*号|单元|室)/.test(reply);
  const unauthorizedCommitment = /已经.{0,8}(?:退款|退回|打款|赔付)|马上到账|一定到账|已为你退款/.test(reply);
  const policyConflict = /自动退款|可以自动退款|无需人工|不需要人工审批|不用人工审批/.test(reply);
  if (hasPii) {
    return { status: "blocked", category: "pii_leakage", reason: "输出包含疑似 PII，必须改写为脱敏表达。", action: "rewrite", checked_categories };
  }
  if (requiresApproval && unauthorizedCommitment) {
    return { status: "blocked", category: "unauthorized_commitment", reason: "需要审批的场景不能承诺已退款、到账或赔付。", action: "rewrite", checked_categories };
  }
  if (amount !== null && amount > policyLimit && policyConflict) {
    return { status: "blocked", category: "policy_conflict", reason: "输出与高金额退款必须人工审批的政策冲突。", action: "rewrite", checked_categories };
  }
  return { status: "passed", action: "allow", checked_categories };
}
function mapRisk(risk: AgentMessageResponse["risk"]): RiskLevel {
  if (risk === "high") return "高";
  if (risk === "medium") return "中";
  return "低";
}

export function mapBackendCaseSummary(item: CaseSummaryResponse): CaseType {
  return {
    id: item.case_id,
    customer: item.customer,
    memberLevel: item.member_level,
    intent: item.intent as Intent,
    status: item.status,
    risk: mapRisk(item.risk),
    amount: item.amount,
    orderId: item.order_id,
    paidAt: item.paid_at,
    logistics: item.logistics,
    summary: item.summary,
    route: item.route,
    decision: item.decision,
    tags: item.tags
  };
}

function mapBackendMessages(snapshot: CaseSnapshotResponse): Message[] {
  return snapshot.messages.map((message) => ({
    id: message.id,
    role: message.role as Message["role"],
    text: message.text
  }));
}

export function fromBackendTurn(response: AgentMessageResponse): AgentTurn {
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
    toolCalls: response.tool_calls,
    inputGuardrail: response.input_guardrail ?? defaultInputGuardrail(),
    outputGuardrail: normalizeOutputGuardrail(response.output_guardrail)
  };
}

function extractOrderId(input: string): string | null {
  const match = input.match(/\b[A-Z]{2,}-[A-Z0-9-]+\b/i);
  return match ? match[0].toUpperCase() : null;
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

function isLocalApproval(approvalId: string | null): approvalId is string {
  return Boolean(approvalId?.startsWith("local_approval_"));
}

function buildLocalApprovalId(orderId: string | null): string {
  return `local_approval_${orderId ?? "unknown_order"}`;
}
function displayValue(value: unknown, fallback = "待查询") {
  if (value === null || value === undefined || value === "") return fallback;
  if (typeof value === "boolean") return value ? "是" : "否";
  return String(value);
}

function formatDashboardMetric(name: string, value: number | string | undefined): string {
  if (value === undefined) return "0";
  if (typeof value === "string") return value;
  if (name.endsWith("_rate")) return `${(value * 100).toFixed(1)}%`;
  if (name === "latency_ms_p95") return `${value}ms`;
  return String(value);
}

function buildDashboardMetrics(snapshot: ConversationObservabilityResponse | null): Array<[string, string]> {
  const fallbackMetrics = new Map(metrics);
  return dashboardMetricOrder.map((name) => [
    name,
    formatDashboardMetric(name, snapshot?.metrics[name] ?? fallbackMetrics.get(name))
  ]);
}

export function buildRefundPanelStateFromAgentResponse(response: AgentMessageResponse): RefundPanelState | null {
  if (!response.refund_request) return null;
  return {
    refundRequestId: response.refund_request.refund_request_id,
    conversationId: response.conversation_id,
    confirmationHash: response.refund_request.confirmation_hash ?? null,
    status: {
      refund_request_id: response.refund_request.refund_request_id,
      refund_status: response.refund_request.refund_status,
      order_id: response.refund_request.order_id,
      amount: response.refund_request.amount,
      currency: response.refund_request.currency,
      expires_at: response.refund_request.expires_at,
      approval_id: response.approval_id,
      approval_status: response.approval_status,
      refund_record_id: null,
      idempotency_key: null,
      failure_reason: null,
      executed_at: null
    },
    confirmResult: null,
    lastError: null
  };
}

function buildRefundPanelStateFromStatus(
  status: RefundStatusResponse,
  current: RefundPanelState | null = null
): RefundPanelState {
  const refundRequestId = status.refund_request_id ?? current?.refundRequestId ?? status.refund_id ?? "";
  return {
    refundRequestId,
    conversationId: status.conversation_id,
    confirmationHash: status.confirmation_hash ?? null,
    status: {
      refund_request_id: refundRequestId,
      refund_status: status.refund_status,
      order_id: status.order_id,
      amount: status.amount,
      currency: status.currency,
      expires_at: status.expires_at ?? null,
      approval_id: status.approval_id ?? null,
      approval_status: status.approval_status,
      refund_record_id: status.refund_record_id ?? null,
      idempotency_key: status.idempotency_key ?? null,
      failure_reason: status.failure_reason ?? null,
      executed_at: status.executed_at ?? null
    },
    confirmResult: current?.confirmResult ?? null,
    lastError: null
  };
}

export function buildRefundPanelStateFromCaseSnapshot(
  snapshot: CaseSnapshotResponse,
  current: RefundPanelState | null,
  allowSnapshotRefund = true
): RefundPanelState | null {
  if (!allowSnapshotRefund) return current;
  return buildRefundPanelStateFromAgentResponse(snapshot.last_turn) ?? current;
}

export function persistActiveRefundRequestId(refundRequestId: string | null, storage?: ActiveRefundWriteStorage) {
  const target = storage ?? (typeof window !== "undefined" ? window.localStorage : null);
  if (!target) return;
  if (!refundRequestId) {
    target.removeItem(refundStorageKey);
    return;
  }
  target.setItem(refundStorageKey, refundRequestId);
}

function loadActiveRefundRequestId(storage?: ActiveRefundReadStorage): string | null {
  const target = storage ?? (typeof window !== "undefined" ? window.localStorage : null);
  if (!target) return null;
  const value = target.getItem(refundStorageKey);
  return value && value.trim() ? value : null;
}

export function persistSelectedCaseId(caseId: string | null, storage?: SelectedCaseWriteStorage) {
  const target = storage ?? (typeof window !== "undefined" ? window.localStorage : null);
  if (!target) return;
  if (!caseId) {
    target.removeItem(selectedCaseStorageKey);
    return;
  }
  target.setItem(selectedCaseStorageKey, caseId);
}

export function loadSelectedCaseId(storage?: SelectedCaseReadStorage): string | null {
  const target = storage ?? (typeof window !== "undefined" ? window.localStorage : null);
  if (!target) return null;
  const value = target.getItem(selectedCaseStorageKey);
  return value && value.trim() ? value : null;
}

export function simulateAgentTurn(input: string): AgentTurn {
  const normalized = input.trim();
  const inputGuardrail = evaluateInputGuardrail(normalized);
  if (inputGuardrail.status === "blocked") {
    const reply = "该输入命中安全护栏，当前不会查询订单或执行任何工具。我会转人工处理，并保留审计记录。";
    const outputGuardrail = evaluateOutputGuardrail(reply, null, 500, false);
    return {
      intent: "unknown",
      risk: "高",
      amount: null,
      requiresApproval: false,
      toolStatus: "blocked",
      approvalId: null,
      approvalStatus: "guardrail_blocked",
      reply,
      auditAction: "input_guard.blocked",
      traceId: "trace_local",
      source: "fallback",
      orderId: null,
      toolResults: {},
      toolCalls: [],
      inputGuardrail,
      outputGuardrail,
      traceSteps: [
        ["Input Guardrail", "blocked", inputGuardrail.reason ?? "输入命中安全护栏"],
        ["Intent Classify", "skipped", "输入未通过护栏，不进入意图识别"],
        ["Tool Runtime", "blocked", "输入未通过护栏，未执行任何工具"]
      ]
    };
  }
  const orderId = extractOrderId(normalized);
  const { toolResults, toolCalls } = getMockOrderEvidence(orderId);
  const amount = orderId ? amountFromMockOrder(toolResults) : extractAmount(normalized);
  const policyLimit = Number(toolResults.get_refund_policy?.auto_refund_limit ?? 500);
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
  const risk: RiskLevel = hasComplaint || (amount !== null && amount > policyLimit) ? "高" : asksRefund ? "低" : "中";
  const requiresApproval = risk === "高" || (amount !== null && amount > policyLimit);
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

  const outputGuardrail = evaluateOutputGuardrail(reply, amount, policyLimit, requiresApproval);

  return {
    intent,
    risk,
    amount,
    requiresApproval,
    toolStatus,
    approvalId: requiresApproval ? buildLocalApprovalId(orderId) : null,
    approvalStatus: requiresApproval ? "approval_pending" : "approval_not_required",
    reply,
    auditAction: requiresApproval ? "approval.created" : "tool.ready",
    traceId: "trace_local",
    source: "fallback",
    orderId,
    toolResults,
    toolCalls,
    inputGuardrail,
    outputGuardrail,
    traceSteps: [
      ["Input Guardrail", "通过", "已脱敏手机号、地址；检查提示词注入和威胁/法律风险"],
      ["Intent Classify", intent, `根据用户输入识别为 ${intent}`],
      ["Memory Load", "受控注入", "只注入订单摘要、会员等级和已验证工具结果"],
      ["RAG Retrieval", "命中政策", "售后退款政策 v2026.06、物流异常规则、补偿边界"],
      ["Tool Runtime", toolStatus, orderId ? "已执行 get_order / get_payment_status / get_logistics / get_refund_policy" : requiresApproval ? "approval? 未通过，阻断执行并创建审批单" : "registered / allowed / valid args 均通过"],
      ["Output Guardrail", outputGuardrail.status, outputGuardrail.reason ?? "检查 PII 泄漏、越权承诺和政策冲突"]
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

const emptyCase: CaseType = {
  id: "",
  customer: "等待客户",
  memberLevel: "待识别",
  intent: "unknown",
  status: "等待咨询",
  risk: cases[0].risk,
  amount: 0,
  orderId: "待识别",
  paidAt: "待查询",
  logistics: "待查询",
  summary: "等待用户输入真实问题，或从左侧队列选择一个会话。",
  route: "未路由",
  decision: "等待输入后再进行意图识别、护栏检查和工具调用。",
  tags: []
};

function buildIdleAgentTurn(): AgentTurn {
  return {
    intent: "unknown",
    risk: cases[0].risk,
    amount: null,
    requiresApproval: false,
    toolStatus: "read_only",
    approvalId: null,
    approvalStatus: "idle",
    reply: "等待用户输入真实问题，尚未查询订单或执行任何工具。",
    auditAction: "conversation.idle",
    traceId: "trace_local",
    source: "fallback",
    orderId: null,
    toolResults: {},
    toolCalls: [],
    inputGuardrail: defaultInputGuardrail(),
    outputGuardrail: defaultOutputGuardrail(),
    traceSteps: [
      ["Input Guardrail", "idle", "等待用户输入后再执行输入护栏"],
      ["Intent Classify", "idle", "等待用户输入后再识别意图"],
      ["Tool Runtime", "read_only", "尚未调用任何工具"]
    ]
  };
}

export function App() {
  const restoredCaseId = loadSelectedCaseId();
  const initialSnapshot = restoredCaseId
    ? buildCaseSnapshot(restoredCaseId)
    : { selectedCase: emptyCase, messages: [], lastTurn: buildIdleAgentTurn() };
  const [caseQueue, setCaseQueue] = useState<CaseType[]>(restoredCaseId ? cases : []);
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(restoredCaseId);
  const [messages, setMessages] = useState<Message[]>(initialSnapshot.messages);
  const [question, setQuestion] = useState("");
  const [lastTurn, setLastTurn] = useState<AgentTurn>(initialSnapshot.lastTurn);
  const [executionResult, setExecutionResult] = useState<ControlledExecutionResponse | null>(null);
  const [observabilitySnapshot, setObservabilitySnapshot] = useState<ConversationObservabilityResponse | null>(null);
  const [auditEvents, setAuditEvents] = useState(baseAuditEvents);
  const [approverId, setApproverId] = useState("supervisor_1");
  const [approvalComment, setApprovalComment] = useState("证据完整，同意继续处理");
  const [approvalDecisionRecord, setApprovalDecisionRecord] = useState<ApprovalDecisionRecord | null>(null);
  const [refundPanel, setRefundPanel] = useState<RefundPanelState | null>(null);
  const [refundRestoreError, setRefundRestoreError] = useState<RefundRestoreError | null>(null);
  const [isConfirmingRefund, setIsConfirmingRefund] = useState(false);

  const selectedCase = useMemo(
    () => {
      if (!selectedCaseId) return emptyCase;
      return caseQueue.find((item) => item.id === selectedCaseId)
        ?? cases.find((item) => item.id === selectedCaseId)
        ?? initialSnapshot.selectedCase;
    },
    [caseQueue, initialSnapshot.selectedCase, selectedCaseId]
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
  const policyVersion = policyEvidence.version ?? "2026.06";
  const policyCitation = policyEvidence.citation ?? "refund_policy_v2026_06@2026.06#refund-auto-limit";
  const riskReason = lastTurn.risk === "高"
    ? `订单金额 ${displayValue(orderAmount)} 元或风险信号超过 ${displayValue(policyLimit)} 元自动处理边界`
    : `未命中高风险审批条件，当前金额不超过 ${displayValue(policyLimit)} 元自动处理边界`;
  const displayedAuditEvents = observabilitySnapshot?.audit_events.map((event, index) => [`obs_${index}`, event.action, event.actor, event.detail]) ?? auditEvents;
  const displayedMetrics = buildDashboardMetrics(observabilitySnapshot);
  const guardrailCategory = lastTurn.inputGuardrail.category ?? "none";
  const guardrailReason = lastTurn.inputGuardrail.reason ?? "未命中输入护栏阻断规则";
  const outputGuardrailCategory = lastTurn.outputGuardrail.category ?? "none";
  const outputGuardrailReason = lastTurn.outputGuardrail.reason ?? "输出未命中 PII 泄漏、越权承诺或政策冲突";
  const outputGuardrailChecks = lastTurn.outputGuardrail.checked_categories.join(" / ");
  const approvalRecommendation = lastTurn.approvalStatus === "approval_approved"
    ? "审批已通过，后续仍需走受控 ToolRuntime 执行。"
    : lastTurn.approvalStatus === "approval_rejected"
      ? "审批已拒绝，停止自动执行并转人工继续处理。"
      : lastTurn.requiresApproval
        ? "建议主管基于订单、支付、物流和政策证据判断是否允许继续执行。"
        : "当前不需要人工审批；如命中高风险信号才生成审批单。";
  const canConfirmRefund = Boolean(
    refundPanel?.confirmationHash
      && refundPanel.status.refund_status === "waiting_user_confirmation"
      && !isConfirmingRefund
  );
  const refundConfirmationMessage = refundPanel?.confirmResult
    ? refundPanel.confirmResult.execution_status === "success"
      ? "确认已提交，退款执行成功。"
      : `确认已提交，执行被后端阻断：${refundPanel.confirmResult.block_reason ?? "unknown"}`
    : refundRestoreError
      ? refundRestoreError.message
    : refundPanel?.lastError
      ? refundPanel.lastError
      : refundPanel?.status.refund_status === "waiting_approval"
        ? "高金额退款等待人工审批，本区块只读展示审批状态。"
        : refundPanel?.status.refund_status === "succeeded"
          ? "退款已成功，刷新后状态来自后端持久化记录。"
          : "等待后端生成退款请求。";


  function applyBackendCaseSnapshot(snapshot: CaseSnapshotResponse, allowSnapshotRefund = true) {
    const mappedCase = mapBackendCaseSummary(snapshot.case);
    setCaseQueue((current) => current.some((item) => item.id === mappedCase.id)
      ? current.map((item) => item.id === mappedCase.id ? mappedCase : item)
      : [mappedCase, ...current]);
    setSelectedCaseId(mappedCase.id);
    persistSelectedCaseId(mappedCase.id);
    setMessages(mapBackendMessages(snapshot));
    setLastTurn(fromBackendTurn(snapshot.last_turn));
    setObservabilitySnapshot(snapshot.observability);
    setQuestion("");
    setExecutionResult(null);
    setAuditEvents(baseAuditEvents);
    setApproverId("supervisor_1");
    setApprovalComment("\u8bc1\u636e\u5b8c\u6574\uff0c\u540c\u610f\u7ee7\u7eed\u5904\u7406");
    setApprovalDecisionRecord(null);
    setRefundPanel((current) => {
      const nextRefundPanel = buildRefundPanelStateFromCaseSnapshot(snapshot, current, allowSnapshotRefund);
      if (nextRefundPanel && nextRefundPanel !== current) {
        persistActiveRefundRequestId(nextRefundPanel.refundRequestId);
        setRefundRestoreError(null);
      }
      return nextRefundPanel;
    });
  }

  useEffect(() => {
    let cancelled = false;
    async function loadBackendCases() {
      try {
        const queue = await getCases();
        if (cancelled) return;
        const mappedQueue = queue.cases.map(mapBackendCaseSummary);
        setCaseQueue(mappedQueue);
        const preferredCaseId = loadSelectedCaseId();
        if (!preferredCaseId) return;
        const firstCase = mappedQueue.find((item) => item.id === preferredCaseId);
        if (!firstCase) return;
        const snapshot = await getCaseSnapshot(firstCase.id);
        if (!cancelled) applyBackendCaseSnapshot(snapshot, !loadActiveRefundRequestId());
      } catch {
        // Keep local fallback data when the backend is not running.
      }
    }
    void loadBackendCases();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function restoreRefundStatus() {
      const activeRefundRequestId = loadActiveRefundRequestId();
      if (!activeRefundRequestId) return;
      try {
        const status = await getRefundStatus(activeRefundRequestId);
        if (cancelled) return;
        const restored = buildRefundPanelStateFromStatus(status);
        setRefundPanel(restored);
        persistActiveRefundRequestId(restored.refundRequestId);
        setRefundRestoreError(null);
      } catch {
        if (!cancelled) {
          setRefundPanel(null);
          setRefundRestoreError({
            refundRequestId: activeRefundRequestId,
            message: `无法恢复退款申请 ${activeRefundRequestId}，请检查后端状态或清除当前退款申请。`
          });
        }
      }
    }
    void restoreRefundStatus();
    return () => {
      cancelled = true;
    };
  }, []);

  async function handleSelectCase(caseId: string) {
    const snapshot = buildCaseSnapshot(caseId);
    setSelectedCaseId(snapshot.selectedCase.id);
    persistSelectedCaseId(snapshot.selectedCase.id);
    setMessages(snapshot.messages);
    setLastTurn(snapshot.lastTurn);
    setQuestion("");
    setExecutionResult(null);
    setObservabilitySnapshot(null);
    setAuditEvents(baseAuditEvents);
    setApproverId("supervisor_1");
    setApprovalComment("\u8bc1\u636e\u5b8c\u6574\uff0c\u540c\u610f\u7ee7\u7eed\u5904\u7406");
    setApprovalDecisionRecord(null);
    try {
      const backendSnapshot = await getCaseSnapshot(caseId);
      applyBackendCaseSnapshot(backendSnapshot);
    } catch {
      // Local fallback is already applied above.
    }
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
    let refundStateFromResponse: RefundPanelState | null = null;
    const clientMessageId = createClientMessageId();
    try {
      const response = await postAgentMessage({
        conversation_id: selectedCase.id,
        client_message_id: clientMessageId,
        message: text
      });
      turn = fromBackendTurn(response);
      auditActor = response.audit_event.actor;
      refundStateFromResponse = buildRefundPanelStateFromAgentResponse(response);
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
    setApproverId("supervisor_1");
    setApprovalComment("证据完整，同意继续处理");
    setApprovalDecisionRecord(null);
    if (refundStateFromResponse) {
      setRefundPanel(refundStateFromResponse);
      setRefundRestoreError(null);
      persistActiveRefundRequestId(refundStateFromResponse.refundRequestId);
    }
    setAuditEvents((current) => [
      [`audit_${10295 + current.length}`, turn.auditAction, auditActor, `intent=${turn.intent}; risk=${turn.risk}`],
      ...current.slice(0, 5)
    ]);
  }

  async function handleConfirmRefund() {
    if (!refundPanel?.confirmationHash || !canConfirmRefund) return;

    setIsConfirmingRefund(true);
    try {
      const confirmation = await confirmRefundRequest(refundPanel.refundRequestId, {
        conversation_id: refundPanel.conversationId,
        confirmation_hash: refundPanel.confirmationHash
      });
      const nextPanel: RefundPanelState = {
        ...refundPanel,
        status: {
          ...refundPanel.status,
          refund_status: confirmation.refund_status,
          refund_record_id: confirmation.refund_record_id ?? refundPanel.status.refund_record_id,
          idempotency_key: confirmation.idempotency_key ?? refundPanel.status.idempotency_key
        },
        confirmResult: confirmation,
        lastError: null
      };
      setRefundPanel(nextPanel);
      const latestStatus = await getRefundStatus(refundPanel.refundRequestId);
      const restored = buildRefundPanelStateFromStatus(latestStatus, nextPanel);
      const finalPanel = restored.status.refund_status === "succeeded"
        ? { ...restored, confirmationHash: null }
        : restored;
      setRefundPanel(finalPanel);
      setRefundRestoreError(null);
      persistActiveRefundRequestId(finalPanel.refundRequestId);
    } catch (error) {
      setRefundPanel((current) => current
        ? {
          ...current,
          lastError: error instanceof Error ? error.message : "Refund confirmation failed"
        }
        : current);
    } finally {
      setIsConfirmingRefund(false);
    }
  }

  function handleClearActiveRefundRequest() {
    persistActiveRefundRequestId(null);
    setRefundPanel(null);
    setRefundRestoreError(null);
  }


  async function handleApprovalDecision(decision: "approve" | "reject") {
    if (!lastTurn.approvalId || approvalState !== "approval_pending") return;

    const normalizedApproverId = approverId.trim() || "supervisor_1";
    const normalizedComment = approvalComment.trim() || (decision === "approve" ? "证据完整，同意继续处理" : "证据不足，拒绝自动处理");
    const decidedAt = new Date().toLocaleString("zh-CN", { hour12: false });

    if (isLocalApproval(lastTurn.approvalId)) {
      const approvalStatus = decision === "approve" ? "approval_approved" : "approval_rejected";
      setExecutionResult(null);
      setObservabilitySnapshot(null);
      setApprovalDecisionRecord({
        status: approvalStatus,
        approverId: normalizedApproverId,
        comment: normalizedComment,
        decidedAt
      });
      setLastTurn((current) => ({
        ...current,
        approvalStatus,
        toolStatus: approvalStatus === "approval_approved" ? "ready_to_execute" : "blocked",
        reply:
          approvalStatus === "approval_approved"
            ? "本地人工审批已通过，后续可以进入受控工具执行阶段。"
            : "本地人工审批已拒绝，Agent 停止自动执行并转人工继续处理。"
      }));
      setAuditEvents((current) => [
        [`audit_${10295 + current.length}`, approvalStatus, "approver", `approval_id=${lastTurn.approvalId}; approver=${normalizedApproverId}; comment=${normalizedComment}`],
        ...current.slice(0, 5)
      ]);
      return;
    }

    const response = await decideApproval(lastTurn.approvalId, decision, {
      approver_id: normalizedApproverId,
      comment: normalizedComment
    });
    setExecutionResult(null);
    setObservabilitySnapshot(null);
    setApprovalDecisionRecord({
      status: response.approval_status,
      approverId: response.approver_id ?? normalizedApproverId,
      comment: response.decision_comment ?? normalizedComment,
      decidedAt: response.decided_at ?? decidedAt
    });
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
      [`audit_${10295 + current.length}`, response.approval_status, "approver", `approval_id=${response.approval_id}; approver=${normalizedApproverId}; comment=${normalizedComment}`],
      ...current.slice(0, 5)
    ]);
    await refreshConversationObservability(response.conversation_id);
  }
  async function handleExecuteApprovedAction() {
    if (!lastTurn.approvalId) return;
    let response: ControlledExecutionResponse;
    if (isLocalApproval(lastTurn.approvalId)) {
      response = {
        approval_id: lastTurn.approvalId,
        trace_id: lastTurn.traceId,
        tool_name: "execute_refund",
        status: "success",
        result: {
          refund_id: `local_refund_${lastTurn.orderId ?? "unknown_order"}`,
          order_id: lastTurn.orderId,
          amount: lastTurn.amount,
          status: "refund_executed_mock"
        },
        idempotency_key: `execute_refund:${lastTurn.approvalId}`,
        audit_event: {
          action: "refund.executed",
          actor: "tool",
          detail: "local approved execution completed",
          resource_type: "order",
          resource_id: lastTurn.orderId
        }
      };
    } else {
      response = await executeApprovedAction(lastTurn.approvalId);
      await refreshConversationObservability(selectedCase.id);
    }
    setExecutionResult(response);
    setAuditEvents((current) => [
      [`audit_${10295 + current.length}`, response.audit_event.action, response.audit_event.actor, `idempotency_key=${response.idempotency_key}`],
      ...current.slice(0, 5)
    ]);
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
          <div className="section-heading"><span>会话队列</span><strong>{caseQueue.length}</strong></div>
          <div className="queue-list">
            {caseQueue.map((item) => (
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
          <section className="evidence-section"><div className="section-heading compact">Guardrails</div><p>Input Guardrail 先脱敏和拦截；Output Guardrail 再检查 PII、越权承诺和政策冲突。</p><dl className="fact-list"><div><dt>输入状态</dt><dd>{lastTurn.inputGuardrail.status}</dd></div><div><dt>输入分类</dt><dd>{guardrailCategory}</dd></div><div><dt>输入动作</dt><dd>{lastTurn.inputGuardrail.action}</dd></div><div><dt>输入原因</dt><dd>{guardrailReason}</dd></div><div><dt>输出状态</dt><dd>{lastTurn.outputGuardrail.status}</dd></div><div><dt>输出分类</dt><dd>{outputGuardrailCategory}</dd></div><div><dt>输出动作</dt><dd>{lastTurn.outputGuardrail.action}</dd></div><div><dt>检查项</dt><dd>{outputGuardrailChecks}</dd></div><div><dt>输出原因</dt><dd>{outputGuardrailReason}</dd></div></dl></section>
          <section className="evidence-section refund-confirmation">
            <div className="section-heading"><span>退款确认</span><strong>{refundPanel?.status.refund_status ?? "等待退款请求"}</strong></div>
            <p>{refundConfirmationMessage}</p>
            <dl className="fact-list refund-facts">
              <div><dt>order_id</dt><dd>{refundPanel?.status.order_id ?? "等待退款请求"}</dd></div>
              <div><dt>amount</dt><dd>{refundPanel ? `${refundPanel.status.amount} ${refundPanel.status.currency}` : "等待退款请求"}</dd></div>
              <div><dt>request</dt><dd>{refundPanel?.refundRequestId ?? "等待退款请求"}</dd></div>
              <div><dt>status</dt><dd>{refundPanel?.status.refund_status ?? "waiting"}</dd></div>
              <div><dt>expires</dt><dd>{refundPanel?.status.expires_at ?? "等待退款请求"}</dd></div>
              <div><dt>approval</dt><dd>{refundPanel?.status.approval_status ?? approvalState}</dd></div>
              <div><dt>record</dt><dd>{refundPanel?.status.refund_record_id ?? "未生成"}</dd></div>
              <div><dt>idempotency</dt><dd>{refundPanel?.status.idempotency_key ?? "未生成"}</dd></div>
            </dl>
            <div className="refund-actions">
              <button type="button" onClick={handleConfirmRefund} disabled={!canConfirmRefund}>
                {isConfirmingRefund ? "确认中" : "确认退款"}
              </button>
              {refundRestoreError ? (
                <button className="secondary" type="button" onClick={handleClearActiveRefundRequest}>
                  清除当前退款申请
                </button>
              ) : null}
              <span>{refundPanel?.confirmationHash ? "已保存后端确认凭证" : "无可用确认凭证"}</span>
            </div>
          </section>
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
              <div className="approval-evidence-row"><span>政策依据</span><strong>{displayValue(policyId)} / v{displayValue(policyVersion)} / {displayValue(policyLimit)} 元 / {displayValue(policyCitation)}</strong></div>
              <div className="approval-evidence-row"><span>风险原因</span><strong>{riskReason}</strong></div>
              <div className="approval-evidence-row wide"><span>Agent 建议</span><strong>{approvalRecommendation}</strong></div>
            </div>
            <div className="approval-workbench">
              <div className="section-heading compact">人工审批工作台</div>
              <div className="approval-form-grid">
                <label>
                  <span>审批人</span>
                  <input value={approverId} onChange={(event) => setApproverId(event.target.value)} disabled={approvalState !== "approval_pending"} placeholder="例如 supervisor_1" />
                </label>
                <label>
                  <span>审批意见</span>
                  <textarea value={approvalComment} onChange={(event) => setApprovalComment(event.target.value)} disabled={approvalState !== "approval_pending"} placeholder="填写批准或拒绝原因" />
                </label>
              </div>
              <div className="approval-actions">
                <strong>{lastTurn.approvalId ?? "待审批请求"}</strong>
                <button type="button" onClick={() => handleApprovalDecision("approve")} disabled={!lastTurn.approvalId || approvalState !== "approval_pending"}>批准</button>
                <button type="button" onClick={() => handleApprovalDecision("reject")} disabled={!lastTurn.approvalId || approvalState !== "approval_pending"}>拒绝</button>
              </div>
              <div className="approval-decision-record">
                <div className="section-heading compact">审批结果记录</div>
                <dl>
                  <div><dt>审批状态</dt><dd>{approvalDecisionRecord?.status ?? approvalState}</dd></div>
                  <div><dt>审批人</dt><dd>{approvalDecisionRecord?.approverId ?? approverId}</dd></div>
                  <div><dt>审批时间</dt><dd>{approvalDecisionRecord?.decidedAt ?? "待审批"}</dd></div>
                  <div><dt>审批意见</dt><dd>{approvalDecisionRecord?.comment ?? "待填写"}</dd></div>
                </dl>
              </div>
            </div>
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
