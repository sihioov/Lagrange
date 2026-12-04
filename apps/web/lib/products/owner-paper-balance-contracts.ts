import { z } from "zod";

export const OWNER_PAPER_BALANCE_PATH =
  "/api/v1/recommendations/owner-beta/paper-balance/read" as const;

const canonicalInteger = /^(?:0|-?[1-9][0-9]*)$/;
const nonnegativeInteger = /^(?:0|[1-9][0-9]*)$/;

const holdingSchema = z
  .object({
    code: z.string().regex(/^[A-Za-z0-9]{6}$/),
    name: z.string().refine((name) => Array.from(name).length <= 80),
    quantity: z.string().regex(nonnegativeInteger),
    orderableQuantity: z.string().regex(nonnegativeInteger),
  })
  .strict();

const snapshotSchema = z
  .object({
    observedAt: z.iso.datetime({ offset: true }),
    depositKrw: z.string().regex(canonicalInteger),
    holdings: z.array(holdingSchema).max(200),
  })
  .strict()
  .superRefine((snapshot, context) => {
    const codes = new Set<string>();
    snapshot.holdings.forEach((holding, index) => {
      if (codes.has(holding.code)) {
        context.addIssue({
          code: "custom",
          message: "duplicate holding code",
          path: ["holdings", index, "code"],
        });
      }
      codes.add(holding.code);
    });
  });

export const ownerPaperBalanceSchema = z
  .object({
    state: z.enum(["current", "stale", "unavailable"]),
    source: z.enum(["fixture", "kis-vts"]),
    lastSuccess: snapshotSchema.nullable(),
  })
  .strict()
  .superRefine((value, context) => {
    if ((value.state === "unavailable") !== (value.lastSuccess === null)) {
      context.addIssue({ code: "custom", message: "state and lastSuccess do not match" });
    }
  });

export type OwnerPaperBalance = z.infer<typeof ownerPaperBalanceSchema>;
