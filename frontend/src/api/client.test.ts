import { afterEach, describe, expect, it, vi } from "vitest";

import { confirmRefundRequest, decideApproval, executeApprovedAction, getCaseSnapshot, getCases, getConversationObservability, getHealth, getRefundStatus, postAgentMessage } from "./client";

describe("getHealth", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("returns the health response json", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          service: "ecommerce-customer-agent",
          status: "ok",
          environment: "test"
        })
      })
    );

    await expect(getHealth()).resolves.toEqual({
      service: "ecommerce-customer-agent",
      status: "ok",
      environment: "test"
    });
    expect(fetch).toHaveBeenCalledWith("/api/health");
  });

  it("throws when the health endpoint fails", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 503 }));

    await expect(getHealth()).rejects.toThrow("Health check failed with status 503");
  });
});


describe("getCases", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("loads case queue summaries from the backend", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          cases: [{ case_id: "CASE-2406-002", customer: "赵*婷", risk: "high", order_id: "ORD-20260623-0917" }]
        })
      })
    );

    await expect(getCases()).resolves.toMatchObject({
      cases: [{ case_id: "CASE-2406-002", risk: "high" }]
    });
    expect(fetch).toHaveBeenCalledWith("/api/cases");
  });
});

describe("getCaseSnapshot", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("loads a backend-driven case snapshot", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          case: { case_id: "CASE-2406-002", order_id: "ORD-20260623-0917", customer: "赵*婷", risk: "high" },
          messages: [{ id: "m1", role: "客户", text: "我要退款" }],
          last_turn: { trace_id: "trace_1", order_id: "ORD-20260623-0917", approval_status: "approval_pending" },
          observability: { conversation_id: "CASE-2406-002", trace_id: "trace_1", trace_steps: [], audit_events: [], metrics: {} }
        })
      })
    );

    await expect(getCaseSnapshot("CASE-2406-002")).resolves.toMatchObject({
      case: { case_id: "CASE-2406-002" },
      last_turn: { approval_status: "approval_pending" }
    });
    expect(fetch).toHaveBeenCalledWith("/api/cases/CASE-2406-002");
  });
});
describe("postAgentMessage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("posts the customer message to the backend agent endpoint", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          conversation_id: "conv_1",
          reply: "超过 500 元，需要 HITL Approval",
          intent: "refund_request",
          risk: "high",
          amount: 1269,
          requires_approval: true,
          approval_status: "approval_pending",
          tool_status: "blocked",
          output_guardrail: {
            status: "passed",
            action: "allow",
            checked_categories: ["pii_leakage", "unauthorized_commitment", "policy_conflict"]
          },
          audit_event: { action: "approval.created", actor: "agent", detail: "intent=refund_request" },
          trace_steps: []
        })
      })
    );

    await expect(
      postAgentMessage({
        conversation_id: "conv_1",
        client_message_id: "client_msg_1",
        message: "我要退 1269 元"
      })
    ).resolves.toMatchObject({
      tool_status: "blocked",
      approval_status: "approval_pending",
      output_guardrail: { status: "passed" }
    });
    expect(fetch).toHaveBeenCalledWith(
      "/api/agent/message",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          conversation_id: "conv_1",
          client_message_id: "client_msg_1",
          message: "我要退 1269 元"
        })
      })
    );
  });
});
describe("decideApproval", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("posts an approval decision", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ approval_id: "approval_1", approval_status: "approval_approved", decided_at: "2026-06-25T12:00:00Z" })
      })
    );

    const result = await decideApproval("approval_1", "approve", { approver_id: "supervisor_1", comment: "ok" });

    expect(result.approval_status).toBe("approval_approved");
    expect(result.decided_at).toBe("2026-06-25T12:00:00Z");
    expect(fetch).toHaveBeenCalledWith(
      "/api/approvals/approval_1/approve",
      expect.objectContaining({ method: "POST" })
    );
  });
});
describe("executeApprovedAction", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("continues an approved action through the controlled execution endpoint", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          approval_id: "approval_1",
          tool_name: "execute_refund",
          status: "success",
          result: { refund_id: "refund_1", order_id: "ORD-20260623-0917", amount: 1269 },
          idempotency_key: "execute_refund:approval_1",
          audit_event: { action: "refund.executed", actor: "tool", detail: "approved execution completed" }
        })
      })
    );

    await expect(executeApprovedAction("approval_1")).resolves.toMatchObject({
      status: "success",
      tool_name: "execute_refund",
      result: { refund_id: "refund_1" }
    });
    expect(fetch).toHaveBeenCalledWith(
      "/api/approvals/approval_1/execute",
      expect.objectContaining({ method: "POST" })
    );
  });
});
describe("getConversationObservability", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("loads trace audit and metrics for a conversation", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          conversation_id: "conv_1",
          trace_id: "trace_1",
          trace_steps: [{ name: "Input Guardrail", status: "passed", detail: "ok" }],
          audit_events: [{ action: "approval.created", actor: "agent", detail: "risk=high", trace_id: "trace_1" }],
          metrics: { request_count: 1, tool_blocked_count: 1 }
        })
      })
    );

    await expect(getConversationObservability("conv_1")).resolves.toMatchObject({
      trace_id: "trace_1",
      metrics: { request_count: 1 }
    });
    expect(fetch).toHaveBeenCalledWith("/api/observability/conversations/conv_1");
  });
});

describe("refund request api", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("loads the persisted refund request aggregate status", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          refund_request_id: "refund_req_1",
          refund_id: null,
          refund_status: "waiting_user_confirmation",
          order_id: "ORD-20260624-1832",
          amount: 328.6,
          currency: "CNY",
          conversation_id: "conv_1",
          trace_id: "trace_1",
          approval_id: null,
          approval_status: "approval_not_required",
          refund_record_id: null,
          idempotency_key: null,
          tool_name: "execute_refund",
          provider_refund_id: null,
          failure_reason: null,
          created_at: "2026-06-27T10:00:00Z",
          updated_at: "2026-06-27T10:00:00Z",
          expires_at: "2026-06-28T10:00:00Z",
          confirmation_hash: "sha256:server-issued",
          executed_at: null,
          failed_at: null,
          canceled_at: null
        })
      })
    );

    await expect(getRefundStatus("refund_req_1")).resolves.toMatchObject({
      refund_request_id: "refund_req_1",
      refund_status: "waiting_user_confirmation",
      order_id: "ORD-20260624-1832",
      amount: 328.6,
      confirmation_hash: "sha256:server-issued"
    });
    expect(fetch).toHaveBeenCalledWith("/api/refunds/refund_req_1");
  });

  it("confirms a refund request with only the server-issued scope and hash", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          refund_request_id: "refund_req_1",
          refund_status: "succeeded",
          execution_status: "success",
          block_reason: null,
          refund_record_id: "refund_1",
          idempotency_key: "execute_refund:refund_req_1"
        })
      })
    );

    await expect(
      confirmRefundRequest("refund_req_1", {
        conversation_id: "conv_1",
        confirmation_hash: "sha256:server-issued"
      })
    ).resolves.toMatchObject({
      refund_status: "succeeded",
      execution_status: "success",
      refund_record_id: "refund_1"
    });
    expect(fetch).toHaveBeenCalledWith(
      "/api/refunds/refund_req_1/confirm",
      expect.objectContaining({
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          conversation_id: "conv_1",
          confirmation_hash: "sha256:server-issued"
        })
      })
    );
  });
});
