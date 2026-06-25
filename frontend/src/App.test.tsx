import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { App, buildCaseSnapshot, mapBackendCaseSummary, simulateAgentTurn } from "./App";

describe("App", () => {
  it("renders an interactive ecommerce support agent console", () => {
    const html = renderToStaticMarkup(<App />);

    expect(html).toContain("售后 Agent 工作台");
    expect(html).toContain("500 元自动退款边界");
    expect(html).toContain("Tool Runtime");
    expect(html).toContain("Tool Results");
    expect(html).toContain("Fallback mode");
    expect(html).toContain("trace_local");
    expect(html).toContain("HITL Approval");
    expect(html).toContain("审批证据");
    expect(html).toContain("订单金额");
    expect(html).toContain("支付状态");
    expect(html).toContain("物流状态");
    expect(html).toContain("政策依据");
    expect(html).toContain("Agent 建议");
    expect(html).toContain("人工审批工作台");
    expect(html).toContain("审批人");
    expect(html).toContain("审批意见");
    expect(html).toContain("审批时间");
    expect(html).toContain("审批结果记录");
    expect(html).toContain("继续执行退款");
    expect(html).toContain("执行结果");
    expect(html).toContain("幂等键");
    expect(html).toContain("Observability API");
    expect(html).toContain("Audit Trail");
    expect(html).toContain("Guardrails");
    expect(html).toContain("请输入客户问题");
    expect(html).toContain("发送问题");
    expect(html).not.toContain("readOnly");
  });

  it("maps backend case summaries into the frontend queue model", () => {
    const item = mapBackendCaseSummary({
      case_id: "CASE-2406-002",
      customer: "赵*婷",
      member_level: "普通会员",
      intent: "refund_request",
      status: "等待主管审批",
      risk: "high",
      amount: 1269,
      order_id: "ORD-20260623-0917",
      paid_at: "2026-06-21 09:42",
      logistics: "运输中，异常滞留 36 小时",
      summary: "退款金额超过 500 元自动退款边界，需要生成审批单并停止自动执行。",
      route: "高金额退款 HITL",
      decision: "收集事实并提交人工审批",
      tags: ["高金额", "HITL"]
    });

    expect(item.id).toBe("CASE-2406-002");
    expect(item.orderId).toBe("ORD-20260623-0917");
    expect(item.risk).toBe("高");
    expect(item.memberLevel).toBe("普通会员");
  });
  it("simulates an agent turn for high-value refunds with HITL approval", () => {
    const turn = simulateAgentTurn("我要退 1269 元，物流一直不动");

    expect(turn.intent).toBe("refund_request");
    expect(turn.risk).toBe("高");
    expect(turn.requiresApproval).toBe(true);
    expect(turn.toolStatus).toBe("blocked");
    expect(turn.reply).toContain("超过 500 元");
    expect(turn.auditAction).toBe("approval.created");
  });

  it("queries mock order tools when an order id is present in fallback mode", () => {
    const turn = simulateAgentTurn("我这个订单有问题，想退款。订单号是 ORD-20260624-1832。");

    expect(turn.intent).toBe("refund_request");
    expect(turn.orderId).toBe("ORD-20260624-1832");
    expect(turn.amount).toBe(328.6);
    expect(turn.risk).toBe("低");
    expect(turn.requiresApproval).toBe(false);
    expect(turn.toolStatus).toBe("ready_to_execute");
    expect(turn.toolResults.get_order.amount).toBe(328.6);
    expect(turn.toolResults.get_payment_status.status).toBe("paid");
    expect(turn.reply).toContain("已查询订单");
  });

  it("simulates an agent turn for low-value refunds as an executable candidate", () => {
    const turn = simulateAgentTurn("耳机坏了，订单 328 元，想退款");

    expect(turn.intent).toBe("refund_request");
    expect(turn.risk).toBe("低");
    expect(turn.requiresApproval).toBe(false);
    expect(turn.toolStatus).toBe("ready_to_execute");
    expect(turn.reply).toContain("用户确认");
  });
  it("builds case-specific messages and tracing when switching queue items", () => {
    const snapshot = buildCaseSnapshot("CASE-2406-002");

    expect(snapshot.selectedCase.id).toBe("CASE-2406-002");
    expect(snapshot.messages.map((message) => message.text).join(" ")).toContain("ORD-20260623-0917");
    expect(snapshot.lastTurn.orderId).toBe("ORD-20260623-0917");
    expect(snapshot.lastTurn.amount).toBe(1269);
    expect(snapshot.lastTurn.risk).toBe("高");
    expect(snapshot.lastTurn.traceSteps.some(([name]) => name === "Tool Runtime")).toBe(true);
  });
  it("creates a local HITL approval request for high-risk fallback turns", () => {
    const snapshot = buildCaseSnapshot("CASE-2406-002");

    expect(snapshot.lastTurn.requiresApproval).toBe(true);
    expect(snapshot.lastTurn.approvalStatus).toBe("approval_pending");
    expect(snapshot.lastTurn.approvalId).toBe("local_approval_ORD-20260623-0917");
  });
});
