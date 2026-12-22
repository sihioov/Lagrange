import { describe, expect, it } from "vitest";
import { ownerEquityDailyDictionary } from "@/lib/i18n/dictionaries/owner-equity-daily";
import {
  OWNER_EQUITY_DAILY_PUBLICATIONS_PATH,
  ownerEquityDailyItemSchema,
  ownerEquityDailyPublicationDetailSchema,
  ownerEquityDailyPublicationPagePath,
  ownerEquityDailyPublicationPageSchema,
  ownerEquityDailyPublicationPath,
  ownerEquityDailySettingsBodySchema,
  ownerEquityDailySettingsResponseSchema,
  ownerEquityDailyStateSchema,
  ownerEquityDailyStatusSchema,
  ownerEquityDailyWaitingReasonSchema,
} from "@/lib/products/owner-equity-daily-contracts";

const PUBLICATION_ID = "00000000-0000-4000-8000-000000000169";
const SNAPSHOT_ID = "00000000-0000-4000-8000-000000000269";

const baseState = {
  session_date: "2026-12-16",
  enabled: true,
  status: "waiting_for_inputs" as const,
  waiting_reason: "snapshot_missing" as const,
  active_count: 2,
  ready_count: 2,
  cutoff_at: "2026-12-16T09:30:00Z",
  latest_publication: null,
};

function makeItem(
  index: number,
  overrides: Partial<{
    instrument_id: string;
    display_name: string | null;
    rank: number;
    condition: "Bullish" | "Neutral" | "Bearish";
    reason: "SELECTED" | "CONDITION_NOT_BULLISH" | "SELECTION_LIMIT_REACHED";
    recommendation_order: number | null;
    target_weight_bps: number;
    return_20: number;
    sma_20: number;
    sma_60: number;
    volatility_120: number;
    membership_id: string;
    generation_id: string;
    generation: number;
  }> = {},
) {
  const code = String(index).padStart(6, "0");
  const suffix = String(1_000 + index).padStart(12, "0");
  return {
    instrument_id: `${code}.KRX`,
    display_name: `Synthetic Stock ${index}`,
    rank: index,
    condition: "Bullish" as const,
    reason: "SELECTED" as const,
    recommendation_order: 1,
    target_weight_bps: 2_000,
    return_20: 0.08,
    sma_20: 105,
    sma_60: 100,
    volatility_120: 0.22,
    membership_id: `00000000-0000-4000-8000-${suffix}`,
    generation_id: `00000000-0000-4000-8000-${String(2_000 + index).padStart(12, "0")}`,
    generation: 1,
    ...overrides,
  };
}

function makePublicationDetail(
  items: readonly ReturnType<typeof makeItem>[],
  overrides: Record<string, unknown> = {},
) {
  const selectedCount = items.filter((item) => item.reason === "SELECTED").length;
  return {
    publication_id: PUBLICATION_ID,
    session_date: "2026-12-16",
    published_at: "2026-12-16T07:45:00Z",
    evaluated_count: items.length,
    selected_count: selectedCount,
    cash_weight_bps: 10_000 - selectedCount * 2_000,
    signal_snapshot_id: SNAPSHOT_ID,
    factor_version: "owner-equity-v2-price-volume-factors-v1",
    rule_version: "owner-equity-daily-v1",
    items: [...items],
    ...overrides,
  };
}

describe("Owner equity daily waiting_reason contracts (#169)", () => {
  it("accepts every closed waiting_reason value when status is waiting_for_inputs", () => {
    expect(ownerEquityDailyWaitingReasonSchema.options).toEqual([
      "evaluation_pending",
      "ready_bars_pending",
      "snapshot_missing",
      "snapshot_generation_mismatch",
      "snapshot_version_unsupported",
      "snapshot_verification_failed",
    ]);

    for (const reason of ownerEquityDailyWaitingReasonSchema.options) {
      const parsed = ownerEquityDailyStateSchema.safeParse({
        ...baseState,
        status: "waiting_for_inputs",
        waiting_reason: reason,
      });
      expect(parsed.success, `waiting_reason=${reason}`).toBe(true);
    }
  });

  it("enforces waiting_reason presence iff status is waiting_for_inputs", () => {
    expect(
      ownerEquityDailyStateSchema.safeParse({
        ...baseState,
        status: "waiting_for_inputs",
        waiting_reason: null,
      }).success,
    ).toBe(false);

    expect(
      ownerEquityDailyStateSchema.safeParse({
        ...baseState,
        status: "waiting_for_inputs",
        waiting_reason: "unlisted_reason",
      }).success,
    ).toBe(false);

    for (const status of ownerEquityDailyStatusSchema.options) {
      if (status === "waiting_for_inputs") continue;
      const withPublication =
        status === "published"
          ? {
              publication_id: "00000000-0000-4000-8000-000000000169",
              session_date: "2026-12-16",
              published_at: "2026-12-16T07:45:00Z",
              evaluated_count: 2,
              selected_count: 1,
              cash_weight_bps: 8_000,
            }
          : null;
      expect(
        ownerEquityDailyStateSchema.safeParse({
          ...baseState,
          status,
          waiting_reason: null,
          latest_publication: withPublication,
        }).success,
        `status=${status} with null waiting_reason`,
      ).toBe(true);
      expect(
        ownerEquityDailyStateSchema.safeParse({
          ...baseState,
          status,
          waiting_reason: "snapshot_missing",
          latest_publication: withPublication,
        }).success,
        `status=${status} with non-null waiting_reason`,
      ).toBe(false);
    }
  });

  it("provides localized non-empty en and ko copy for every waiting_reason", () => {
    for (const locale of ["en", "ko"] as const) {
      const messages = ownerEquityDailyDictionary[locale].waitingReasonMessages;
      expect(Object.keys(messages).sort()).toEqual(
        [...ownerEquityDailyWaitingReasonSchema.options].sort(),
      );
      for (const reason of ownerEquityDailyWaitingReasonSchema.options) {
        expect(messages[reason].trim().length, `${locale}.${reason}`).toBeGreaterThan(0);
      }
    }
  });
});

describe("Owner equity daily schemas and path helpers (D-08)", () => {
  it("rejects inconsistent state counts, missing published summary, and unknown fields", () => {
    expect(
      ownerEquityDailyStateSchema.safeParse({
        ...baseState,
        active_count: 1,
        ready_count: 2,
      }).success,
    ).toBe(false);

    expect(
      ownerEquityDailyStateSchema.safeParse({
        ...baseState,
        status: "published",
        waiting_reason: null,
        latest_publication: null,
      }).success,
    ).toBe(false);

    expect(
      ownerEquityDailyStateSchema.safeParse({
        ...baseState,
        unexpected_field: true,
      }).success,
    ).toBe(false);
  });

  it("enforces selected vs non-selected item weight, order, and bullish condition invariants", () => {
    expect(ownerEquityDailyItemSchema.safeParse(makeItem(1)).success).toBe(true);
    expect(
      ownerEquityDailyItemSchema.safeParse(
        makeItem(2, {
          display_name: null,
          condition: "Neutral",
          reason: "CONDITION_NOT_BULLISH",
          recommendation_order: null,
          target_weight_bps: 0,
        }),
      ).success,
    ).toBe(true);
    expect(
      ownerEquityDailyItemSchema.safeParse(
        makeItem(6, {
          condition: "Bullish",
          reason: "SELECTION_LIMIT_REACHED",
          recommendation_order: null,
          target_weight_bps: 0,
        }),
      ).success,
    ).toBe(true);

    expect(
      ownerEquityDailyItemSchema.safeParse(makeItem(1, { target_weight_bps: 1_500 })).success,
    ).toBe(false);
    expect(
      ownerEquityDailyItemSchema.safeParse(makeItem(1, { recommendation_order: null })).success,
    ).toBe(false);
    expect(
      ownerEquityDailyItemSchema.safeParse(makeItem(1, { condition: "Neutral" })).success,
    ).toBe(false);
    expect(
      ownerEquityDailyItemSchema.safeParse(makeItem(1, { condition: "Bearish" })).success,
    ).toBe(false);

    expect(
      ownerEquityDailyItemSchema.safeParse(
        makeItem(3, {
          condition: "Neutral",
          reason: "CONDITION_NOT_BULLISH",
          recommendation_order: 2,
          target_weight_bps: 0,
        }),
      ).success,
    ).toBe(false);
    expect(
      ownerEquityDailyItemSchema.safeParse(
        makeItem(3, {
          condition: "Bullish",
          reason: "SELECTION_LIMIT_REACHED",
          recommendation_order: null,
          target_weight_bps: 2_000,
        }),
      ).success,
    ).toBe(false);

    expect(
      ownerEquityDailyItemSchema.safeParse(makeItem(1, { instrument_id: "005930" })).success,
    ).toBe(false);
    expect(ownerEquityDailyItemSchema.safeParse(makeItem(1, { display_name: "" })).success).toBe(
      false,
    );
    expect(
      ownerEquityDailyItemSchema.safeParse(makeItem(1, { return_20: Number.NaN })).success,
    ).toBe(false);
    expect(
      ownerEquityDailyItemSchema.safeParse(
        makeItem(1, { volatility_120: Number.POSITIVE_INFINITY }),
      ).success,
    ).toBe(false);
  });

  it("enforces exact 10,000 bp totals across B/C/F, 0-selected 100% cash, and 5-selected 0% cash publications", () => {
    const bcfItems = [
      makeItem(1, {
        condition: "Neutral",
        reason: "CONDITION_NOT_BULLISH",
        recommendation_order: null,
        target_weight_bps: 0,
      }),
      makeItem(2, { recommendation_order: 1 }),
      makeItem(3, { recommendation_order: 2 }),
      makeItem(4, {
        condition: "Bearish",
        reason: "CONDITION_NOT_BULLISH",
        recommendation_order: null,
        target_weight_bps: 0,
      }),
      makeItem(5, {
        condition: "Neutral",
        reason: "CONDITION_NOT_BULLISH",
        recommendation_order: null,
        target_weight_bps: 0,
      }),
      makeItem(6, { recommendation_order: 3 }),
    ];
    const bcfDetail = ownerEquityDailyPublicationDetailSchema.parse(
      makePublicationDetail(bcfItems),
    );
    expect(bcfDetail.evaluated_count).toBe(6);
    expect(bcfDetail.selected_count).toBe(3);
    expect(bcfDetail.cash_weight_bps).toBe(4_000);

    const zeroSelectedItems = [
      makeItem(1, {
        condition: "Neutral",
        reason: "CONDITION_NOT_BULLISH",
        recommendation_order: null,
        target_weight_bps: 0,
      }),
      makeItem(2, {
        condition: "Bearish",
        reason: "CONDITION_NOT_BULLISH",
        recommendation_order: null,
        target_weight_bps: 0,
      }),
    ];
    const zeroSelectedDetail = ownerEquityDailyPublicationDetailSchema.parse(
      makePublicationDetail(zeroSelectedItems),
    );
    expect(zeroSelectedDetail.selected_count).toBe(0);
    expect(zeroSelectedDetail.cash_weight_bps).toBe(10_000);

    const fiveSelectedItems = [1, 2, 3, 4, 5].map((order) =>
      makeItem(order, { recommendation_order: order }),
    );
    const fiveSelectedDetail = ownerEquityDailyPublicationDetailSchema.parse(
      makePublicationDetail(fiveSelectedItems),
    );
    expect(fiveSelectedDetail.selected_count).toBe(5);
    expect(fiveSelectedDetail.cash_weight_bps).toBe(0);

    expect(
      ownerEquityDailyPublicationDetailSchema.safeParse(
        makePublicationDetail(bcfItems, { cash_weight_bps: 3_999 }),
      ).success,
    ).toBe(false);
    expect(
      ownerEquityDailyPublicationDetailSchema.safeParse(
        makePublicationDetail(bcfItems, { cash_weight_bps: 4_001 }),
      ).success,
    ).toBe(false);
    expect(
      ownerEquityDailyPublicationDetailSchema.safeParse(
        makePublicationDetail(bcfItems, { evaluated_count: 5 }),
      ).success,
    ).toBe(false);
    expect(
      ownerEquityDailyPublicationDetailSchema.safeParse(
        makePublicationDetail(bcfItems, { selected_count: 2 }),
      ).success,
    ).toBe(false);
    expect(
      ownerEquityDailyPublicationDetailSchema.safeParse(
        makePublicationDetail([], {
          evaluated_count: 0,
          selected_count: 0,
          cash_weight_bps: 10_000,
        }),
      ).success,
    ).toBe(false);
    expect(
      ownerEquityDailyPublicationDetailSchema.safeParse(
        makePublicationDetail(bcfItems, { extra: "nope" }),
      ).success,
    ).toBe(false);
  });

  it("validates publication pages and settings request/response contracts strictly", () => {
    const summary = {
      publication_id: PUBLICATION_ID,
      session_date: "2026-12-16",
      published_at: "2026-12-16T07:45:00Z",
      evaluated_count: 6,
      selected_count: 3,
      cash_weight_bps: 4_000,
    };
    expect(
      ownerEquityDailyPublicationPageSchema.safeParse({
        items: [summary],
        next_cursor: "offset:1",
        has_more: true,
      }).success,
    ).toBe(true);
    expect(
      ownerEquityDailyPublicationPageSchema.safeParse({
        items: [],
        next_cursor: "",
        has_more: false,
      }).success,
    ).toBe(false);
    expect(
      ownerEquityDailyPublicationPageSchema.safeParse({
        items: Array.from({ length: 51 }, () => summary),
        next_cursor: null,
        has_more: false,
      }).success,
    ).toBe(false);

    expect(ownerEquityDailySettingsBodySchema.parse({ enabled: true })).toEqual({ enabled: true });
    expect(ownerEquityDailySettingsResponseSchema.parse({ enabled: false })).toEqual({
      enabled: false,
    });
    expect(ownerEquityDailySettingsBodySchema.safeParse({ enabled: "true" }).success).toBe(false);
    expect(
      ownerEquityDailySettingsResponseSchema.safeParse({ enabled: true, extra: 1 }).success,
    ).toBe(false);
  });

  it("validates UUIDs and encodes cursors in Daily path helpers", () => {
    expect(ownerEquityDailyPublicationPath(PUBLICATION_ID)).toBe(
      `${OWNER_EQUITY_DAILY_PUBLICATIONS_PATH}/${PUBLICATION_ID}`,
    );
    expect(() => ownerEquityDailyPublicationPath("not-a-uuid")).toThrow();
    expect(() => ownerEquityDailyPublicationPath("../settings")).toThrow();

    expect(ownerEquityDailyPublicationPagePath()).toBe(
      `${OWNER_EQUITY_DAILY_PUBLICATIONS_PATH}?limit=20`,
    );
    expect(ownerEquityDailyPublicationPagePath(null)).toBe(
      `${OWNER_EQUITY_DAILY_PUBLICATIONS_PATH}?limit=20`,
    );
    expect(ownerEquityDailyPublicationPagePath("2026-12-15|id/with+chars")).toBe(
      `${OWNER_EQUITY_DAILY_PUBLICATIONS_PATH}?limit=20&cursor=2026-12-15%7Cid%2Fwith%2Bchars`,
    );
  });
});
