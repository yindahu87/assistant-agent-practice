import type { AgentMessageResponse } from "./api/client";

export type RiskLevel = "低" | "中" | "高";
export type Intent = "refund_request" | "order_query" | "logistics_tracking" | "complaint" | "unknown";

export type CaseType = {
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

export const cases: CaseType[] = [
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

export const mockOrders: Record<string, Record<string, unknown>> = {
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

export const mockPayments: Record<string, Record<string, unknown>> = {
  "ORD-20260624-1832": { order_id: "ORD-20260624-1832", status: "paid", paid_at: "2026-06-22 14:18" },
  "ORD-20260623-0917": { order_id: "ORD-20260623-0917", status: "paid", paid_at: "2026-06-21 09:42" },
  "ORD-20260620-7721": { order_id: "ORD-20260620-7721", status: "paid", paid_at: "2026-06-20 20:01" }
};

export const mockLogistics: Record<string, Record<string, unknown>> = {
  "ORD-20260624-1832": { order_id: "ORD-20260624-1832", status: "signed", detail: "已签收 18 小时" },
  "ORD-20260623-0917": { order_id: "ORD-20260623-0917", status: "in_transit_exception", detail: "运输中，异常滞留 36 小时" },
  "ORD-20260620-7721": { order_id: "ORD-20260620-7721", status: "signed", detail: "已签收 4 天" }
};

export const mockRefundPolicy = {
  policy_id: "refund_policy_v2026_06",
  version: "2026.06",
  auto_refund_limit: 500,
  citation: "refund_policy_v2026_06@2026.06#refund-auto-limit",
  requires_user_confirmation: true,
  high_risk_handoff: ["投诉", "差评", "法律", "账户异常", "高金额"]
};

export function getMockOrderEvidence(orderId: string | null): {
  toolResults: Record<string, Record<string, unknown>>;
  toolCalls: AgentMessageResponse["tool_calls"];
} {
  if (!orderId) return { toolResults: {}, toolCalls: [] };
  const toolResults: Record<string, Record<string, unknown>> = {
    get_order: mockOrders[orderId] ?? { order_id: orderId, status: "not_found" },
    get_payment_status: mockPayments[orderId] ?? { order_id: orderId, status: "not_found" },
    get_logistics: mockLogistics[orderId] ?? { order_id: orderId, status: "not_found" },
    get_refund_policy: mockRefundPolicy
  };
  const toolCalls: AgentMessageResponse["tool_calls"] = Object.entries(toolResults).map(([toolName, result]) => ({
    tool_name: toolName,
    status: "success",
    args_masked: toolName === "get_refund_policy" ? {} : { order_id: orderId },
    result_preview: result
  }));
  return { toolResults, toolCalls };
}