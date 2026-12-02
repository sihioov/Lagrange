import type { components } from "@lagrange/api-contract";
import { z } from "zod";

type Schema = components["schemas"];

const publicationIdSchema = z.uuid().brand<"InvitedEtfPublicationId">();
const runIdSchema = z.uuid().brand<"InvitedEtfRunId">();
const dateSchema = z.iso.date();

export const invitedEtfBaselineSchema = z
  .object({
    end_date: dateSchema,
    max_drawdown_pct: z.number().finite().max(0),
    start_date: dateSchema,
    total_return_pct: z.number().finite(),
  })
  .strict() satisfies z.ZodType<Schema["InvitedEtfBaseline"]>;

export const invitedEtfCostAssumptionSchema = z
  .object({
    commission_rate: z.literal(0.00015),
    min_commission_krw: z.literal(1000),
    profile_id: z.literal("KRX_ETF_DEFAULT"),
    sell_tax_rate: z.literal(0),
    slippage_bps: z.literal(10),
    version: z.literal("1"),
  })
  .strict() satisfies z.ZodType<Schema["InvitedEtfCostAssumption"]>;

export const invitedEtfTargetSchema = z
  .object({
    reason: z.string().min(1).max(280),
    symbol: z.string().regex(/^SIM(?:00[1-9]|01[01])$/),
    weight_pct: z.number().finite().min(0).max(100),
  })
  .strict() satisfies z.ZodType<Schema["InvitedEtfTarget"]>;

export const invitedEtfPublicationSchema = z
  .object({
    as_of: dateSchema,
    baseline: invitedEtfBaselineSchema,
    benchmark: z.literal("equal_weight_buy_and_hold_synthetic_universe_v1"),
    cost_assumption: invitedEtfCostAssumptionSchema,
    dataset_version: z.literal("invited-synthetic-etf-v1"),
    earliest_start: dateSchema,
    id: publicationIdSchema,
    strategy_version: z.literal("inverse_volatility@1.0.0"),
    targets: z.array(invitedEtfTargetSchema).min(1).max(11),
  })
  .strict() satisfies z.ZodType<Schema["InvitedEtfPublication"]>;

export const invitedEtfTodaySchema = z.discriminatedUnion("status", [
  z
    .object({
      publication: invitedEtfPublicationSchema,
      status: z.literal("current"),
    })
    .strict(),
  z
    .object({
      publication: invitedEtfPublicationSchema.nullable(),
      status: z.enum(["stale", "closed", "pending_close"]),
    })
    .strict(),
  z
    .object({
      publication: z.null(),
      status: z.literal("unavailable"),
    })
    .strict(),
]) satisfies z.ZodType<Schema["InvitedEtfToday"]>;

export const invitedEtfRunInputSchema = z
  .object({
    end_date: dateSchema,
    start_date: dateSchema,
  })
  .strict() satisfies z.ZodType<Schema["InvitedEtfRunBody"]>;

export const invitedEtfRunSchema = z.discriminatedUnion("status", [
  z
    .object({
      id: runIdSchema,
      result: z.null(),
      status: z.enum(["queued", "running", "failed"]),
    })
    .strict(),
  z
    .object({
      id: runIdSchema,
      result: invitedEtfBaselineSchema,
      status: z.literal("completed"),
    })
    .strict(),
]) satisfies z.ZodType<Schema["InvitedEtfRun"]>;

export type InvitedEtfBaseline = z.infer<typeof invitedEtfBaselineSchema>;
export type InvitedEtfCostAssumption = z.infer<typeof invitedEtfCostAssumptionSchema>;
export type InvitedEtfPublication = z.infer<typeof invitedEtfPublicationSchema>;
export type InvitedEtfPublicationId = z.infer<typeof publicationIdSchema>;
export type InvitedEtfRun = z.infer<typeof invitedEtfRunSchema>;
export type InvitedEtfRunId = z.infer<typeof runIdSchema>;
export type InvitedEtfRunInput = z.infer<typeof invitedEtfRunInputSchema>;
export type InvitedEtfTarget = z.infer<typeof invitedEtfTargetSchema>;
export type InvitedEtfToday = z.infer<typeof invitedEtfTodaySchema>;
