import { mutateWithCsrf, type BrowserClientOptions } from "@/lib/api/browser-client";
import { parseBrowserApiResponse } from "@/lib/api/browser-response";
import {
  OWNER_PAPER_BALANCE_PATH,
  ownerPaperBalanceSchema,
} from "@/lib/products/owner-paper-balance-contracts";

export async function readOwnerPaperBalance(options: BrowserClientOptions = {}) {
  const response = await mutateWithCsrf(OWNER_PAPER_BALANCE_PATH, {
    ...options,
    method: "POST",
    timeoutMs: 25_000,
  });
  return parseBrowserApiResponse(response, ownerPaperBalanceSchema, options);
}
