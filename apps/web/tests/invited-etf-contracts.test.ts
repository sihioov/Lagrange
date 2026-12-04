import { describe, expect, it } from "vitest";
import {
  type InvitedEtfToday,
  invitedEtfRunInputSchema,
  invitedEtfRunSchema,
  invitedEtfTodaySchema,
} from "@/lib/products/invited-etf-contracts";

const publication = {
  as_of: "2026-11-30",
  baseline: {
    end_date: "2026-11-30",
    max_drawdown_pct: -1.75,
    start_date: "2026-11-01",
    total_return_pct: 4.25,
  },
  benchmark: "equal_weight_buy_and_hold_synthetic_universe_v1",
  cost_assumption: {
    commission_rate: 0.00015,
    min_commission_krw: 1000,
    profile_id: "KRX_ETF_DEFAULT",
    sell_tax_rate: 0,
    slippage_bps: 10,
    version: "1",
  },
  dataset_version: "invited-synthetic-etf-v1",
  earliest_start: "2026-01-01",
  id: "00000000-0000-4000-8000-000000000101",
  strategy_version: "inverse_volatility@1.0.0",
  targets: [
    {
      reason: "Synthetic allocation rationale for the browser fixture.",
      symbol: "SIM001",
      weight_pct: 60,
    },
  ],
};

describe("invited ETF API contracts", () => {
  it("keeps each today status distinct while parsing the optional publication", () => {
    const publishedStatuses = [
      "current",
      "pending_close",
    ] satisfies readonly InvitedEtfToday["status"][];
    for (const status of publishedStatuses) {
      expect(invitedEtfTodaySchema.parse({ publication, status })).toMatchObject({
        publication: { id: publication.id },
        status,
      });
    }
    expect(invitedEtfTodaySchema.parse({ publication: null, status: "stale" })).toEqual({
      publication: null,
      status: "stale",
    });
    expect(invitedEtfTodaySchema.parse({ publication, status: "stale" })).toMatchObject({
      publication: { id: publication.id },
      status: "stale",
    });
    const emptyStatuses = ["unavailable"] satisfies readonly InvitedEtfToday["status"][];
    for (const status of emptyStatuses) {
      expect(invitedEtfTodaySchema.parse({ publication: null, status })).toEqual({
        publication: null,
        status,
      });
    }
    expect(invitedEtfTodaySchema.safeParse({ publication: null, status: "current" }).success).toBe(
      false,
    );
    expect(invitedEtfTodaySchema.parse({ publication, status: "closed" })).toMatchObject({
      publication: { id: publication.id },
      status: "closed",
    });
  });

  it("rejects a positive drawdown and request fields that would vary the fixed strategy", () => {
    expect(
      invitedEtfTodaySchema.safeParse({
        publication: {
          ...publication,
          baseline: { ...publication.baseline, max_drawdown_pct: 0.5 },
        },
        status: "current",
      }).success,
    ).toBe(false);
    expect(
      invitedEtfRunInputSchema.safeParse({
        end_date: "2026-11-20",
        start_date: "2026-11-10",
        strategy_version: "client-chosen",
      }).success,
    ).toBe(false);
  });

  it("parses UUID run IDs and preserves percentage-point results without scaling", () => {
    const run = invitedEtfRunSchema.parse({
      id: "00000000-0000-4000-8000-000000000201",
      result: {
        end_date: "2026-11-20",
        max_drawdown_pct: -0.75,
        start_date: "2026-11-10",
        total_return_pct: 1.25,
      },
      status: "completed",
    });

    expect(invitedEtfRunSchema.safeParse({ ...run, result: null }).success).toBe(false);
    expect(run.result?.total_return_pct).toBe(1.25);
    expect(run.result?.max_drawdown_pct).toBe(-0.75);
  });
});
