import { type BrowserClientOptions, mutateWithCsrf } from "@/lib/api/browser-client";
import { parseBrowserApiResponse } from "@/lib/api/browser-response";
import {
  OWNER_EQUITY_DAILY_SETTINGS_PATH,
  OWNER_EQUITY_DAILY_STATE_PATH,
  ownerEquityDailyPublicationPagePath,
  ownerEquityDailyPublicationPath,
  ownerEquityDailyPublicationDetailSchema,
  ownerEquityDailyPublicationPageSchema,
  ownerEquityDailySettingsBodySchema,
  ownerEquityDailySettingsResponseSchema,
  ownerEquityDailyStateSchema,
  type OwnerEquityDailyPublicationDetailModel,
  type OwnerEquityDailyPublicationPageModel,
  type OwnerEquityDailySettingsResponseModel,
  type OwnerEquityDailyStateModel,
} from "./owner-equity-daily-contracts";

export type OwnerEquityDailyBrowserOptions = BrowserClientOptions & {
  readonly fetcher?: typeof fetch;
  readonly origin?: string;
  readonly signal?: AbortSignal;
};

function requestUrl(path: string, origin: string | undefined): string {
  return origin === undefined ? path : new URL(path, origin).toString();
}

export async function getOwnerEquityDailyState(
  options: OwnerEquityDailyBrowserOptions = {},
): Promise<OwnerEquityDailyStateModel> {
  const response = await (options.fetcher ?? fetch)(
    requestUrl(OWNER_EQUITY_DAILY_STATE_PATH, options.origin),
    {
      cache: "no-store",
      credentials: "same-origin",
      ...(options.signal === undefined ? {} : { signal: options.signal }),
    },
  );
  return parseBrowserApiResponse(response, ownerEquityDailyStateSchema, options);
}

export async function getOwnerEquityDailyPublications(
  cursor: string | null,
  options: OwnerEquityDailyBrowserOptions = {},
): Promise<OwnerEquityDailyPublicationPageModel> {
  const response = await (options.fetcher ?? fetch)(
    requestUrl(ownerEquityDailyPublicationPagePath(cursor), options.origin),
    {
      cache: "no-store",
      credentials: "same-origin",
      ...(options.signal === undefined ? {} : { signal: options.signal }),
    },
  );
  return parseBrowserApiResponse(response, ownerEquityDailyPublicationPageSchema, options);
}

export async function getOwnerEquityDailyPublication(
  publicationId: string,
  options: OwnerEquityDailyBrowserOptions = {},
): Promise<OwnerEquityDailyPublicationDetailModel> {
  const response = await (options.fetcher ?? fetch)(
    requestUrl(ownerEquityDailyPublicationPath(publicationId), options.origin),
    {
      cache: "no-store",
      credentials: "same-origin",
      ...(options.signal === undefined ? {} : { signal: options.signal }),
    },
  );
  return parseBrowserApiResponse(response, ownerEquityDailyPublicationDetailSchema, options);
}

export async function putOwnerEquityDailySettings(
  enabled: boolean,
  idempotencyKey: string,
  options: OwnerEquityDailyBrowserOptions = {},
): Promise<OwnerEquityDailySettingsResponseModel> {
  const response = await mutateWithCsrf(OWNER_EQUITY_DAILY_SETTINGS_PATH, {
    ...options,
    idempotencyKey,
    json: ownerEquityDailySettingsBodySchema.parse({ enabled }),
    method: "PUT",
  });
  const result = await parseBrowserApiResponse(
    response,
    ownerEquityDailySettingsResponseSchema,
    options,
  );
  if (result.enabled !== enabled) {
    throw new Error("Daily setting response did not match the requested value.");
  }
  return result;
}
