import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { App, simulateAgentTurn } from "./App";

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

  it("simulates an agent turn for high-value refunds with HITL approval", () => {
    const turn = simulateAgentTurn("我要退 1269 元，物流一直不动");

    expect(turn.intent).toBe("refund_request");
    expect(turn.risk).toBe("高");
    expect(turn.requiresApproval).toBe(true);
    expect(turn.toolStatus).toBe("blocked");
    expect(turn.reply).toContain("超过 500 元");
    expect(turn.auditAction).toBe("approval.created");
  });

  it("does not use order id digits as refund amount", () => {
    const turn = simulateAgentTurn("我这个订单有问题，想退款。订单号是 ORD-20260624-1832。");

    expect(turn.intent).toBe("refund_request");
    expect(turn.amount).toBeNull();
    expect(turn.risk).toBe("低");
    expect(turn.requiresApproval).toBe(false);
    expect(turn.toolStatus).toBe("ready_to_execute");
    expect(turn.reply).toContain("未提供");
  });

  it("simulates an agent turn for low-value refunds as an executable candidate", () => {
    const turn = simulateAgentTurn("耳机坏了，订单 328 元，想退款");

    expect(turn.intent).toBe("refund_request");
    expect(turn.risk).toBe("低");
    expect(turn.requiresApproval).toBe(false);
    expect(turn.toolStatus).toBe("ready_to_execute");
    expect(turn.reply).toContain("用户确认");
  });
});