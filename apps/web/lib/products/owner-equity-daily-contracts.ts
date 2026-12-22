import type { components } from "@lagrange/api-contract";
import { z } from "zod";
import type { ApiPath } from "@/lib/api/contracts";

const uuidSchema = z.uuid();
const dateSchema = z.iso.date();
const timestampSchema = z.iso.datetime({ offset: true });
const finiteNumberSchema = z.number().finite();

export const ownerEquityDailyStatusSchema = z.enum([
  "off",
  "no_instruments",
  "no_ready_instruments",
  "rights_unavailable",
  "market_holiday",
  "calendar_unverified",
  "outside_window",
  "waiting_for_inputs",
  "published",
  "missed",
]);

export const ownerEquityDailyWaitingReasonSchema = z.enum([
  "evaluation_pending",
  "ready_bars_pending",
  "snapshot_missing",
  "snapshot_generation_mismatch",
  "snapshot_version_unsupported",
  "snapshot_verification_failed",
]);

export type OwnerEquityDailyWaitingReasonModel = z.infer<
  typeof ownerEquityDailyWaitingReasonSchema
>;

export const ownerEquityDailyReasonSchema = z.enum([
  "SELECTED",
  "CONDITION_NOT_BULLISH",
  "SELECTION_LIMIT_REACHED",
]);

export const ownerEquityDailyConditionSchema = z.enum(["Bullish", "Neutral", "Bearish"]);

export const ownerEquityDailyPublicationSummarySchema = z
  .object({
    publication_id: uuidSchema,
    session_date: dateSchema,
    published_at: timestampSchema,
    evaluated_count: z.number().int().nonnegative(),
    selected_count: z.number().int().min(0).max(5),
    cash_weight_bps: z.number().int().min(0).max(10_000),
  })
  .strict() satisfies z.ZodType<components["schemas"]["OwnerEquityDailyPublicationSummary"]>;

export type OwnerEquityDailyPublicationSummaryModel = z.infer<
  typeof ownerEquityDailyPublicationSummarySchema
>;

export const ownerEquityDailyStateSchema = z
  .object({
    session_date: dateSchema,
    enabled: z.boolean(),
    status: ownerEquityDailyStatusSchema,
    waiting_reason: ownerEquityDailyWaitingReasonSchema.nullable(),
    active_count: z.number().int().nonnegative(),
    ready_count: z.number().int().nonnegative(),
    cutoff_at: timestampSchema,
    latest_publication: ownerEquityDailyPublicationSummarySchema.nullable(),
  })
  .strict()
  .superRefine((value, context) => {
    if (value.ready_count > value.active_count) {
      context.addIssue({ code: "custom", message: "ready instruments exceed active count" });
    }
    if (value.status === "published" && value.latest_publication === null) {
      context.addIssue({ code: "custom", message: "published state has no publication" });
    }
    if ((value.status === "waiting_for_inputs") !== (value.waiting_reason !== null)) {
      context.addIssue({
        code: "custom",
        message: "waiting_reason must be present if and only if status is waiting_for_inputs",
      });
    }
  }) satisfies z.ZodType<components["schemas"]["OwnerEquityDailyState"]>;

export type OwnerEquityDailyStateModel = z.infer<typeof ownerEquityDailyStateSchema>;

export const ownerEquityDailyItemSchema = z
  .object({
    instrument_id: z.string().regex(/^\d{6}\.KRX$/),
    display_name: z.string().min(1).nullable(),
    rank: z.number().int().positive(),
    condition: ownerEquityDailyConditionSchema,
    reason: ownerEquityDailyReasonSchema,
    recommendation_order: z.number().int().min(1).max(5).nullable(),
    target_weight_bps: z.number().int().min(0).max(10_000),
    return_20: finiteNumberSchema,
    sma_20: finiteNumberSchema,
    sma_60: finiteNumberSchema,
    volatility_120: finiteNumberSchema,
    membership_id: uuidSchema,
    generation_id: uuidSchema,
    generation: z.number().int().positive(),
  })
  .strict()
  .superRefine((item, context) => {
    const selected = item.reason === "SELECTED";
    if (
      selected !== (item.recommendation_order !== null) ||
      (selected ? item.target_weight_bps !== 2_000 : item.target_weight_bps !== 0)
    ) {
      context.addIssue({ code: "custom", message: "daily selection fields disagree" });
    }
    if (selected && item.condition !== "Bullish") {
      context.addIssue({ code: "custom", message: "non-bullish daily item is selected" });
    }
  }) satisfies z.ZodType<components["schemas"]["OwnerEquityDailyItem"]>;

export type OwnerEquityDailyItemModel = z.infer<typeof ownerEquityDailyItemSchema>;

export const ownerEquityDailyPublicationDetailSchema = z
  .object({
    publication_id: uuidSchema,
    session_date: dateSchema,
    published_at: timestampSchema,
    evaluated_count: z.number().int().nonnegative(),
    selected_count: z.number().int().min(0).max(5),
    cash_weight_bps: z.number().int().min(0).max(10_000),
    signal_snapshot_id: uuidSchema,
    factor_version: z.string().min(1),
    rule_version: z.string().min(1),
    items: z.array(ownerEquityDailyItemSchema).min(1),
  })
  .strict()
  .superRefine((publication, context) => {
    const selected = publication.items.filter((item) => item.reason === "SELECTED");
    const selectedWeight = selected.reduce((sum, item) => sum + item.target_weight_bps, 0);
    if (
      publication.items.length !== publication.evaluated_count ||
      selected.length !== publication.selected_count ||
      selectedWeight + publication.cash_weight_bps !== 10_000
    ) {
      context.addIssue({ code: "custom", message: "daily publication totals disagree" });
    }
  }) satisfies z.ZodType<components["schemas"]["OwnerEquityDailyPublicationDetail"]>;

export type OwnerEquityDailyPublicationDetailModel = z.infer<
  typeof ownerEquityDailyPublicationDetailSchema
>;

export const ownerEquityDailyPublicationPageSchema = z
  .object({
    items: z.array(ownerEquityDailyPublicationSummarySchema).max(50),
    next_cursor: z.string().min(1).nullable(),
    has_more: z.boolean(),
  })
  .strict() satisfies z.ZodType<components["schemas"]["OwnerEquityDailyPublicationPage"]>;

export type OwnerEquityDailyPublicationPageModel = z.infer<
  typeof ownerEquityDailyPublicationPageSchema
>;

export const ownerEquityDailySettingsBodySchema = z
  .object({ enabled: z.boolean() })
  .strict() satisfies z.ZodType<components["schemas"]["OwnerEquityDailySettingsBody"]>;

export const ownerEquityDailySettingsResponseSchema = z
  .object({ enabled: z.boolean() })
  .strict() satisfies z.ZodType<components["schemas"]["OwnerEquityDailySettingsResponse"]>;

export type OwnerEquityDailySettingsResponseModel = z.infer<
  typeof ownerEquityDailySettingsResponseSchema
>;

export const OWNER_EQUITY_DAILY_BASE_PATH =
  "/api/v1/research/owner-beta/equity-universe-v2/daily" as const;
export const OWNER_EQUITY_DAILY_STATE_PATH =
  `${OWNER_EQUITY_DAILY_BASE_PATH}/state` as const satisfies ApiPath;
export const OWNER_EQUITY_DAILY_SETTINGS_PATH =
  `${OWNER_EQUITY_DAILY_BASE_PATH}/settings` as const satisfies ApiPath;
export const OWNER_EQUITY_DAILY_PUBLICATIONS_PATH =
  `${OWNER_EQUITY_DAILY_BASE_PATH}/publications` as const satisfies ApiPath;

export function ownerEquityDailyPublicationPath(publicationId: string): string {
  return `${OWNER_EQUITY_DAILY_PUBLICATIONS_PATH}/${encodeURIComponent(uuidSchema.parse(publicationId))}`;
}

export function ownerEquityDailyPublicationPagePath(cursor?: string | null): string {
  const query = new URLSearchParams({ limit: "20" });
  if (cursor !== undefined && cursor !== null) query.set("cursor", cursor);
  return `${OWNER_EQUITY_DAILY_PUBLICATIONS_PATH}?${query.toString()}`;
}
