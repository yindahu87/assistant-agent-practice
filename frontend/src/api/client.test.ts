import { afterEach, describe, expect, it, vi } from "vitest";

import { decideApproval, getHealth, postAgentMessage } from "./client";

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
          audit_event: { action: "approval.created", actor: "agent", detail: "intent=refund_request" },
          trace_steps: []
        })
      })
    );

    await expect(
      postAgentMessage({ conversation_id: "conv_1", message: "我要退 1269 元" })
    ).resolves.toMatchObject({ tool_status: "blocked", approval_status: "approval_pending" });
    expect(fetch).toHaveBeenCalledWith(
      "/api/agent/message",
      expect.objectContaining({ method: "POST", body: JSON.stringify({ conversation_id: "conv_1", message: "我要退 1269 元" }) })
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
        json: async () => ({ approval_id: "approval_1", approval_status: "approval_approved" })
      })
    );

    await expect(
      decideApproval("approval_1", "approve", { approver_id: "supervisor_1", comment: "ok" })
    ).resolves.toMatchObject({ approval_status: "approval_approved" });
    expect(fetch).toHaveBeenCalledWith(
      "/api/approvals/approval_1/approve",
      expect.objectContaining({ method: "POST" })
    );
  });
});