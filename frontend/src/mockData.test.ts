import { describe, expect, it } from "vitest";

import { cases, getMockOrderEvidence } from "./mockData";

describe("mockData", () => {
  it("returns order payment logistics and policy evidence by order id", () => {
    const evidence = getMockOrderEvidence("ORD-20260623-0917");

    expect(evidence.toolResults.get_order.amount).toBe(1269);
    expect(evidence.toolResults.get_order.customer_name_masked).toBe("赵*婷");
    expect(evidence.toolResults.get_payment_status.status).toBe("paid");
    expect(evidence.toolResults.get_logistics.status).toBe("in_transit_exception");
    expect(evidence.toolResults.get_refund_policy.auto_refund_limit).toBe(500);
    expect(evidence.toolResults.get_refund_policy.policy_id).toBe("refund_policy_v2026_06");
    expect(evidence.toolResults.get_refund_policy.version).toBe("2026.06");
    expect(evidence.toolResults.get_refund_policy.citation).toBe("refund_policy_v2026_06@2026.06#refund-auto-limit");
    expect(evidence.toolCalls.map((call) => call.tool_name)).toEqual([
      "get_order",
      "get_payment_status",
      "get_logistics",
      "get_refund_policy"
    ]);
  });

  it("exports queue cases from the same mock data source", () => {
    expect(cases.map((item) => item.id)).toEqual(["CASE-2406-001", "CASE-2406-002", "CASE-2406-003"]);
  });
});