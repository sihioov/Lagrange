import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { OwnerBetaProductRoute } from "@/components/pages/owner-beta-product-route";
import { StatePanel } from "@/components/states/state-panel";
import { StockBetaDetailPolicyNotice } from "@/components/stock-beta/detail/widgets/policy-boundary-widget";
import { stockBetaIntradayTransport } from "@/components/stock-beta/quote/intraday-quotes-mode";
import { matchReadyIntradayQuoteMembership } from "@/components/stock-beta/quote/membership";
import {
  StockBetaDetail,
  StockBetaDetailBackLink,
} from "@/components/stock-beta/stock-beta-detail";
import { StockBetaTerminalPage } from "@/components/stock-beta/terminal";
import { ApiProblem, isLoginRequiredError } from "@/lib/api/response";
import { getProductApi } from "@/lib/api/server-products";
import { type StockBetaDictionary, stockBetaDictionary } from "@/lib/i18n/dictionaries/stock-beta";
import type { Locale } from "@/lib/i18n/locale";
import { getLocale } from "@/lib/i18n/server";
import {
  assertOwnerEquityV2ChartMatchesExpectation,
  type OwnerEquityV2ChartModel,
  type OwnerEquityV2MembershipModel,
} from "@/lib/products/equity-signals-contracts";

export const dynamic = "force-dynamic";
export const fetchCache = "force-no-store";
export const revalidate = 0;
export const metadata: Metadata = { title: "Stock signal beta detail" };

export type StockBetaDetailPageProps = {
  readonly params: Promise<{ readonly instrument: string }>;
};

type StockBetaDetailFreshness = Pick<OwnerEquityV2ChartModel, "freshness" | "expected_as_of">;
type OverlapRefreshFailure = NonNullable<OwnerEquityV2MembershipModel["refresh_failure"]> & {
  readonly code: "INCREMENTAL_OVERLAP_CHANGED";
};
type IsolatedOverlapMembership = OwnerEquityV2MembershipModel & {
  readonly lifecycle: "READY";
  readonly refresh_failure: OverlapRefreshFailure;
};

function isOverlapConflictedReadyMembership(
  membership: OwnerEquityV2MembershipModel,
  instrument: string,
): membership is IsolatedOverlapMembership {
  return (
    membership.instrument_id === instrument &&
    membership.lifecycle === "READY" &&
    membership.refresh_failure?.code === "INCREMENTAL_OVERLAP_CHANGED"
  );
}

async function findIsolatedOverlapMembership(
  api: Awaited<ReturnType<typeof getProductApi>> | null,
  instrument: string,
): Promise<IsolatedOverlapMembership | null> {
  if (api === null) return null;
  try {
    const { memberships } = await api.getOwnerEquityV2Memberships();
    return (
      memberships.find((membership) =>
        isOverlapConflictedReadyMembership(membership, instrument),
      ) ?? null
    );
  } catch (error) {
    if (isLoginRequiredError(error)) redirect("/login");
    return null;
  }
}

function detailErrorPage(
  t: StockBetaDictionary,
  instrument: string,
  kind: "blocked" | "empty" | "error",
  title: string,
  message: string,
) {
  return (
    <StockBetaTerminalPage
      context={<StockBetaDetailBackLink backHref="/stock-beta" t={t} />}
      title={t.detailTitle(instrument)}
    >
      <StockBetaDetailPolicyNotice t={t} />
      <StatePanel kind={kind} message={message} title={title} />
    </StockBetaTerminalPage>
  );
}

async function renderStockBetaDetailProduct(
  instrument: string,
  t: StockBetaDictionary,
  locale: Locale,
  streamSessionKey: string,
) {
  let api: Awaited<ReturnType<typeof getProductApi>> | null = null;
  try {
    const transport = stockBetaIntradayTransport();
    const intradayEnabled = transport !== "off";
    api = await getProductApi();
    const detail = await api.getOwnerEquityV2SignalDetail(instrument);

    let memberships: readonly OwnerEquityV2MembershipModel[] = [];
    try {
      memberships = (await api.getOwnerEquityV2Memberships()).memberships;
    } catch (error) {
      if (isLoginRequiredError(error)) throw error;
    }
    const matchingMembership = matchReadyIntradayQuoteMembership(memberships, {
      instrument_id: detail.signal.instrument_id,
      generation: detail.signal.generation,
    });

    let freshness: StockBetaDetailFreshness | null = null;
    if (matchingMembership !== null) {
      try {
        const chart = await api.getOwnerEquityV2Chart(
          detail.signal.instrument_id,
          detail.snapshot.snapshot_id,
          "1m",
        );
        const verifiedChart = assertOwnerEquityV2ChartMatchesExpectation(chart, {
          asOf: detail.snapshot.as_of,
          generation: detail.signal.generation,
          instrumentId: detail.signal.instrument_id,
          range: "1m",
          snapshotId: detail.snapshot.snapshot_id,
        });
        freshness = {
          expected_as_of: verifiedChart.expected_as_of,
          freshness: verifiedChart.freshness,
        };
      } catch (error) {
        if (isLoginRequiredError(error)) throw error;
      }
    }

    return (
      <StockBetaDetail
        detail={detail}
        freshness={freshness}
        refreshFailure={matchingMembership?.refresh_failure ?? null}
        intradayEnabled={intradayEnabled}
        marketStreamEnabled={transport === "market_ws"}
        streamSessionKey={streamSessionKey}
        streamMemberships={
          intradayEnabled && matchingMembership !== null ? [matchingMembership] : []
        }
        intradayMembership={intradayEnabled ? matchingMembership : null}
        locale={locale}
        t={t}
      />
    );
  } catch (error) {
    if (isLoginRequiredError(error)) redirect("/login");
    if (error instanceof ApiProblem) {
      if (error.code === "OWNER_EQUITY_SNAPSHOT_UNAVAILABLE")
        return detailErrorPage(
          t,
          instrument,
          "blocked",
          t.signalUnavailableTitle,
          t.signalUnavailableMessage,
        );
      if (error.code === "OWNER_EQUITY_INTEGRITY_FAILED")
        return detailErrorPage(t, instrument, "error", t.integrityTitle, t.integrityMessage);
      if (error.code === "RESOURCE_NOT_FOUND") {
        const isolated = await findIsolatedOverlapMembership(api, instrument);
        if (isolated !== null) {
          return detailErrorPage(
            t,
            instrument,
            "blocked",
            t.isolatedConflictTitle,
            t.isolatedConflictMessage({
              admittedDate: isolated.coverage.last_session,
              firstConflict: isolated.refresh_failure.first_conflict,
              requestedThrough: isolated.refresh_failure.requested_through,
            }),
          );
        }
        return detailErrorPage(
          t,
          instrument,
          "empty",
          t.instrumentNotFoundTitle,
          t.instrumentNotFoundMessage,
        );
      }
      if (error.code === "OWNER_EQUITY_MEMBERSHIP_NOT_FOUND")
        return detailErrorPage(
          t,
          instrument,
          "empty",
          t.instrumentNotFoundTitle,
          t.instrumentNotFoundMessage,
        );
      return detailErrorPage(
        t,
        instrument,
        "error",
        t.genericUnavailableTitle,
        t.requestFailure(error.code),
      );
    }
    return detailErrorPage(
      t,
      instrument,
      "error",
      t.genericUnavailableTitle,
      t.genericUnavailableMessage,
    );
  }
}

export default async function StockBetaDetailPage({ params }: StockBetaDetailPageProps) {
  const { instrument } = await params;
  const locale = await getLocale();
  return OwnerBetaProductRoute({
    product: "stock-beta",
    renderProduct: (session) =>
      renderStockBetaDetailProduct(
        instrument,
        stockBetaDictionary[locale],
        locale,
        `${session.user_id}:${session.expires_at_secs}`,
      ),
    title: stockBetaDictionary[locale].pageTitle,
  });
}
