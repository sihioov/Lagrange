import { describe, expect, it } from "vitest";
import { ownerPaperBalanceSchema } from "@/lib/products/owner-paper-balance-contracts";

describe("Owner paper balance contract", () => {
  it("accepts zero deposit and empty holdings", () => {
    expect(
      ownerPaperBalanceSchema.safeParse({
        state: "current",
        source: "fixture",
        lastSuccess: {
          observedAt: "2026-12-05T09:00:00+09:00",
          depositKrw: "0",
          holdings: [],
        },
      }).success,
    ).toBe(true);
  });

  it("requires lastSuccess even when unavailable", () => {
    expect(
      ownerPaperBalanceSchema.safeParse({ state: "unavailable", source: "fixture" }).success,
    ).toBe(false);
    expect(
      ownerPaperBalanceSchema.safeParse({
        state: "unavailable",
        source: "fixture",
        lastSuccess: null,
      }).success,
    ).toBe(true);
  });

  it("rejects inconsistent states and malformed quantities", () => {
    expect(
      ownerPaperBalanceSchema.safeParse({
        state: "unavailable",
        source: "fixture",
        lastSuccess: {
          observedAt: "2026-12-05T09:00:00+09:00",
          depositKrw: "321000",
          holdings: [],
        },
      }).success,
    ).toBe(false);
    expect(
      ownerPaperBalanceSchema.safeParse({
        state: "stale",
        source: "kis-vts",
        lastSuccess: {
          observedAt: "2026-12-05T09:00:00+09:00",
          depositKrw: "321000",
          holdings: [
            { code: "069500", name: "Synthetic ETF", quantity: "08", orderableQuantity: "4" },
          ],
        },
      }).success,
    ).toBe(false);
  });

  it("rejects duplicate holding codes so rows have a stable unique key", () => {
    expect(
      ownerPaperBalanceSchema.safeParse({
        state: "current",
        source: "fixture",
        lastSuccess: {
          observedAt: "2026-12-05T09:00:00+09:00",
          depositKrw: "0",
          holdings: [
            { code: "069500", name: "Synthetic ETF", quantity: "8", orderableQuantity: "4" },
            { code: "069500", name: "Duplicate", quantity: "1", orderableQuantity: "1" },
          ],
        },
      }).success,
    ).toBe(false);
  });
});
