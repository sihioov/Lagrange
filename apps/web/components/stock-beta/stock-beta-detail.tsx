import Link from "next/link";
import type { StockBetaDictionary } from "@/lib/i18n/dictionaries/stock-beta";
import type { Locale } from "@/lib/i18n/locale";
import type {
  OwnerEquityV2ChartModel,
  OwnerEquityV2MembershipModel,
  OwnerEquityV2SignalDetailModel,
} from "@/lib/products/equity-signals-contracts";
import styles from "./detail/detail.module.css";
import { StockBetaDetailRefreshButton } from "./detail/refresh-button";
import { StockBetaDetailLayout } from "./detail/stock-beta-detail-layout";
import { IntradayStreamProvider } from "./quote/intraday-stream-provider";
import { StockBetaTerminalPage } from "./terminal";

export function StockBetaDetailBackLink({
  backHref,
  t,
}: {
  readonly backHref: string;
  readonly t: StockBetaDictionary;
}) {
  return (
    <Link className={styles["backLink"]} href={backHref}>
      ← {t.backToWorkspace}
    </Link>
  );
}

function StockBetaDetailFreshness({
  detail,
  freshness,
  refreshFailure,
  t,
}: {
  readonly detail: OwnerEquityV2SignalDetailModel;
  readonly freshness: Pick<OwnerEquityV2ChartModel, "freshness" | "expected_as_of"> | null;
  readonly refreshFailure: NonNullable<OwnerEquityV2MembershipModel["refresh_failure"]> | null;
  readonly t: StockBetaDictionary;
}) {
  const expectedAsOf = freshness?.expected_as_of ?? null;
  const statusMessage =
    freshness === null || freshness.freshness === "UNVERIFIABLE" || expectedAsOf === null
      ? t.unverifiableChartMessage
      : freshness.freshness === "STALE"
        ? t.staleDetailFreshnessMessage(detail.snapshot.as_of, expectedAsOf)
        : t.currentDetailFreshnessMessage(detail.snapshot.as_of, expectedAsOf);

  return (
    <section
      aria-label={t.detailFreshnessHeading}
      className={styles["detailFreshness"]}
      data-testid="stock-beta-detail-freshness"
    >
      <div className={styles["detailFreshnessHeader"]}>
        <h2>{t.detailFreshnessHeading}</h2>
        <StockBetaDetailRefreshButton
          refreshLabel={t.detailRefreshLabel}
          refreshingLabel={t.detailRefreshingLabel}
        />
      </div>
      <dl className={styles["detailFreshnessFacts"]}>
        <div>
          <dt>{t.admittedDataDateLabel}</dt>
          <dd data-testid="stock-beta-detail-as-of">{detail.snapshot.as_of}</dd>
        </div>
        <div>
          <dt>{t.expectedAsOfLabel}</dt>
          <dd data-testid="stock-beta-detail-expected-as-of">
            {expectedAsOf ?? t.notAvailableLabel}
          </dd>
        </div>
        <div>
          <dt>{t.detailFreshnessStatusLabel}</dt>
          <dd data-testid="stock-beta-detail-freshness-status">
            <span role="status">{statusMessage}</span>
          </dd>
        </div>
      </dl>
      {refreshFailure === null ? null : (
        <p
          className={styles["detailRefreshFailure"]}
          data-testid="stock-beta-detail-refresh-failure"
        >
          <strong>{t.refreshFailed}</strong>{" "}
          <span>
            {`${t.refreshRequestedThroughLabel}: ${refreshFailure.requested_through}.`}{" "}
            {refreshFailure.code === "INCREMENTAL_OVERLAP_CHANGED"
              ? `${t.refreshOverlapChanged} `
              : ""}
            {t.refreshPreservedData}
          </span>{" "}
          <code title={t.failureCodeLabel}>{refreshFailure.code}</code>
        </p>
      )}
    </section>
  );
}

export function StockBetaDetail({
  backHref = "/stock-beta",
  detail,
  freshness = null,
  refreshFailure = null,
  intradayEnabled = false,
  marketStreamEnabled = false,
  streamSessionKey = null,
  streamMemberships = [],
  intradayMembership = null,
  locale,
  t,
}: {
  readonly backHref?: string;
  readonly detail: OwnerEquityV2SignalDetailModel;
  readonly freshness?: Pick<OwnerEquityV2ChartModel, "freshness" | "expected_as_of"> | null;
  readonly refreshFailure?: NonNullable<OwnerEquityV2MembershipModel["refresh_failure"]> | null;
  readonly intradayEnabled?: boolean;
  readonly marketStreamEnabled?: boolean;
  readonly streamSessionKey?: string | null;
  readonly streamMemberships?: readonly OwnerEquityV2MembershipModel[];
  readonly intradayMembership?: OwnerEquityV2MembershipModel | null;
  readonly locale?: Locale;
  readonly t: StockBetaDictionary;
}) {
  const resolvedLocale = locale ?? "en";
  const viewModel = {
    backHref,
    copy: t,
    detail,
    intradayEnabled,
    marketStreamEnabled,
    intradayMembership,
    locale: resolvedLocale,
  } as const;
  return (
    <IntradayStreamProvider
      enabled={intradayEnabled && marketStreamEnabled}
      sessionKey={streamSessionKey}
      memberships={streamMemberships}
    >
      <StockBetaTerminalPage
        asOf={
          <span>
            {t.asOfLabel} <strong>{detail.snapshot.as_of}</strong>
          </span>
        }
        context={<StockBetaDetailBackLink backHref={backHref} t={t} />}
        snapshot={
          <dl className={styles["detailSnapshotStrip"]}>
            <div>
              <dt>{t.instrumentCodeLabel}</dt>
              <dd>{detail.signal.instrument_id}</dd>
            </div>
            <div>
              <dt>{t.generationLabel}</dt>
              <dd>{detail.signal.generation}</dd>
            </div>
            <div>
              <dt>{t.rankLabel}</dt>
              <dd>{detail.signal.rank}</dd>
            </div>
            <div>
              <dt>{t.conditionLabel}</dt>
              <dd>{detail.signal.condition}</dd>
            </div>
            <div>
              <dt>{t.snapshotIdLabel}</dt>
              <dd>{detail.snapshot.snapshot_id}</dd>
            </div>
          </dl>
        }
        title={t.detailTitle(detail.signal.instrument_id)}
      >
        <StockBetaDetailFreshness
          detail={detail}
          freshness={freshness}
          refreshFailure={refreshFailure}
          t={t}
        />
        <StockBetaDetailLayout viewModel={viewModel} />
      </StockBetaTerminalPage>
    </IntradayStreamProvider>
  );
}
