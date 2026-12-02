import { z } from "zod";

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
  .strict();

export const invitedEtfCostAssumptionSchema = z
  .object({
    commission_rate: z.number().finite().min(0),
    min_commission_krw: z.number().int().min(0),
    profile_id: z.string().min(1),
    sell_tax_rate: z.number().finite().min(0),
    slippage_bps: z.number().int().min(0),
    version: z.string().min(1),
  })
  .strict();

export const invitedEtfTargetSchema = z
  .object({
    reason: z.string().min(1),
    symbol: z.string().min(1),
    weight_pct: z.number().finite().min(0).max(100),
  })
  .strict();

export const invitedEtfPublicationSchema = z
  .object({
    as_of: dateSchema,
    baseline: invitedEtfBaselineSchema,
    benchmark: z.string().min(1),
    cost_assumption: invitedEtfCostAssumptionSchema,
    dataset_version: z.string().min(1),
    earliest_start: dateSchema,
    id: publicationIdSchema,
    strategy_version: z.string().min(1),
    targets: z.array(invitedEtfTargetSchema),
  })
  .strict();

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
      status: z.literal("stale"),
    })
    .strict(),
  z
    .object({
      publication: z.null(),
      status: z.literal("unavailable"),
    })
    .strict(),
  z
    .object({
      publication: invitedEtfPublicationSchema.nullable(),
      status: z.literal("closed"),
    })
    .strict(),
]);

export const invitedEtfRunInputSchema = z
  .object({
    end_date: dateSchema,
    start_date: dateSchema,
  })
  .strict();

export const invitedEtfRunSchema = z
  .object({
    id: runIdSchema,
    result: invitedEtfBaselineSchema.nullable(),
    status: z.enum(["queued", "running", "completed", "failed"]),
  })
  .strict();

export type InvitedEtfBaseline = z.infer<typeof invitedEtfBaselineSchema>;
export type InvitedEtfCostAssumption = z.infer<typeof invitedEtfCostAssumptionSchema>;
export type InvitedEtfPublication = z.infer<typeof invitedEtfPublicationSchema>;
export type InvitedEtfPublicationId = z.infer<typeof publicationIdSchema>;
export type InvitedEtfRun = z.infer<typeof invitedEtfRunSchema>;
export type InvitedEtfRunId = z.infer<typeof runIdSchema>;
export type InvitedEtfRunInput = z.infer<typeof invitedEtfRunInputSchema>;
export type InvitedEtfTarget = z.infer<typeof invitedEtfTargetSchema>;
export type InvitedEtfToday = z.infer<typeof invitedEtfTodaySchema>;
