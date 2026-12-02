import { mutateWithCsrf } from "@/lib/api/browser-client";
import { parseBrowserApiResponse } from "@/lib/api/browser-response";
import {
  type InvitedEtfPublicationId,
  type InvitedEtfRunId,
  type InvitedEtfRunInput,
  invitedEtfRunInputSchema,
  invitedEtfRunSchema,
  invitedEtfTodaySchema,
} from "./invited-etf-contracts";

export const INVITED_ETF_TODAY_PATH = "/api/v1/invited-etf/today" as const;

export function invitedEtfPublicationRunsPath(
  publicationId: InvitedEtfPublicationId,
): `/api/v1/invited-etf/publications/${string}/runs` {
  return `/api/v1/invited-etf/publications/${encodeURIComponent(publicationId)}/runs`;
}

export function invitedEtfRunPath(runId: InvitedEtfRunId): string {
  return `/api/v1/invited-etf/runs/${encodeURIComponent(runId)}`;
}

export async function getInvitedEtfToday({ signal }: { readonly signal: AbortSignal }) {
  const response = await fetch(INVITED_ETF_TODAY_PATH, {
    cache: "no-store",
    credentials: "same-origin",
    headers: { Accept: "application/json" },
    method: "GET",
    signal,
  });
  return parseBrowserApiResponse(response, invitedEtfTodaySchema, { signal });
}

export async function createInvitedEtfRun({
  input,
  publicationId,
  signal,
}: {
  readonly input: InvitedEtfRunInput;
  readonly publicationId: InvitedEtfPublicationId;
  readonly signal: AbortSignal;
}) {
  const body = invitedEtfRunInputSchema.parse(input);
  const response = await mutateWithCsrf(invitedEtfPublicationRunsPath(publicationId), {
    json: body,
    method: "POST",
    signal,
  });
  return parseBrowserApiResponse(response, invitedEtfRunSchema, { signal });
}

export async function getInvitedEtfRun({
  runId,
  signal,
}: {
  readonly runId: InvitedEtfRunId;
  readonly signal: AbortSignal;
}) {
  const response = await fetch(invitedEtfRunPath(runId), {
    cache: "no-store",
    credentials: "same-origin",
    headers: { Accept: "application/json" },
    method: "GET",
    signal,
  });
  return parseBrowserApiResponse(response, invitedEtfRunSchema, { signal });
}
