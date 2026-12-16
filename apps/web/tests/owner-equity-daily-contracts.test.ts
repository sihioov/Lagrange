import { describe, expect, it } from "vitest";
import { ownerEquityDailyDictionary } from "@/lib/i18n/dictionaries/owner-equity-daily";
import {
  ownerEquityDailyStateSchema,
  ownerEquityDailyStatusSchema,
  ownerEquityDailyWaitingReasonSchema,
} from "@/lib/products/owner-equity-daily-contracts";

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
