import type { components } from "@lagrange/api-contract";
import { z } from "zod";
import { type BrowserClientOptions, mutateWithCsrf } from "@/lib/api/browser-client";
import { parseBrowserApiResponse } from "@/lib/api/browser-response";
import { strategyConfigSchema } from "@/lib/products/contracts";
import {
  type OwnerBetaDailyStateModel,
  ownerBetaDailyConfigPath,
  ownerBetaDailyStatePath,
  ownerBetaDailyStateSchema,
} from "@/lib/products/owner-beta-daily-contracts";

const vtsHandoffAcceptedSchema = z
  .object({
    request_id: z.uuid().refine((value) => value !== "00000000-0000-0000-0000-000000000000"),
    expires_at: z.iso.datetime({ offset: true }),
    status: z.literal("accepted"),
  })
  .strict() satisfies z.ZodType<components["schemas"]["OwnerBetaVtsHandoffAccepted"]>;

export type OwnerBetaVtsHandoffAccepted = z.infer<typeof vtsHandoffAcceptedSchema>;

export async function createOwnerBetaVtsPreviewHandoff(
  configId: string,
  state: OwnerBetaDailyStateModel,
  options: BrowserClientOptions = {},
): Promise<OwnerBetaVtsHandoffAccepted> {
  if (
    z.uuid().parse(configId) === "00000000-0000-0000-0000-000000000000" ||
    state.state !== "CURRENT" ||
    state.published_run_id === null ||
    state.recommendation_as_of === null ||
    state.published_at === null
  ) {
    throw new Error("A current Daily publication is required for a VTS handoff.");
  }
  const response = await mutateWithCsrf(
    "/api/v1/recommendations/owner-beta/price-only/vts-handoff",
    {
      ...options,
      json: {
        strategy_config_id: configId,
        published_run_id: state.published_run_id,
        recommendation_as_of: state.recommendation_as_of,
        published_at: state.published_at,
        target_instrument_id: "069500.KRX",
        purpose: { kind: "preview" },
      },
      method: "POST",
    },
  );
  return parseBrowserApiResponse(response, vtsHandoffAcceptedSchema, options);
}

export async function saveOwnerBetaDailyPreference(
  configId: string,
  enabled: boolean,
  options: BrowserClientOptions = {},
) {
  const response = await mutateWithCsrf(ownerBetaDailyConfigPath(configId), {
    ...options,
    json: { owner_beta_daily_enabled: enabled },
    method: "PATCH",
  });
  const config = await parseBrowserApiResponse(response, strategyConfigSchema, options);
  if (config.id !== configId || config.owner_beta_daily_enabled !== enabled) {
    throw new Error("Daily preference response did not match the requested configuration.");
  }
  return config;
}

export async function fetchOwnerBetaDailyState(
  configId: string,
  options: BrowserClientOptions & { readonly signal?: AbortSignal } = {},
) {
  const path = ownerBetaDailyStatePath(configId);
  const url = options.origin === undefined ? path : new URL(path, options.origin).toString();
  const response = await (options.fetcher ?? fetch)(url, {
    cache: "no-store",
    credentials: "same-origin",
    ...(options.signal === undefined ? {} : { signal: options.signal }),
  });
  return parseBrowserApiResponse(response, ownerBetaDailyStateSchema, options);
}
