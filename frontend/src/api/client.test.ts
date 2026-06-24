import { afterEach, describe, expect, it, vi } from "vitest";

import { getHealth } from "./client";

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
