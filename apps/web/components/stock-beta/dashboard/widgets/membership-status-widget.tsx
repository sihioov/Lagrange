"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";
import { StatusPill, type StatusTone } from "@/components/states/status-pill";
import type {
  OwnerEquityV2Lifecycle,
  OwnerEquityV2MembershipModel,
} from "@/lib/products/equity-signals-contracts";
import { WidgetFrame } from "../../shared/widget-frame";
import styles from "../dashboard.module.css";
import type { StockBetaDashboardCopy, StockBetaDashboardWidgetViewModel } from "../types";

function lifecycleLabel(value: OwnerEquityV2Lifecycle, t: StockBetaDashboardCopy): string {
  const labels = {
    BACKFILLING: t.lifecycleBackfilling,
    DISABLED: t.lifecycleDisabled,
    FAILED: t.lifecycleFailed,
    INSUFFICIENT_HISTORY: t.lifecycleInsufficientHistory,
    MATERIALIZING: t.lifecycleMaterializing,
    READY: t.lifecycleReady,
    REQUESTED: t.lifecycleRequested,
    VALIDATING: t.lifecycleValidating,
  } as const;
  return labels[value];
}

function lifecycleTone(value: OwnerEquityV2Lifecycle): StatusTone {
  if (value === "READY") return "success";
  if (value === "FAILED") return "error";
  if (value === "INSUFFICIENT_HISTORY") return "warning";
  if (value === "DISABLED") return "neutral";
  return "info";
}

export function isOverlapIsolatedMembership(
  membership: OwnerEquityV2MembershipModel,
  snapshotInstrumentIds: ReadonlySet<string> | null,
): boolean {
  return (
    membership.lifecycle === "READY" &&
    membership.refresh_failure?.code === "INCREMENTAL_OVERLAP_CHANGED" &&
    snapshotInstrumentIds !== null &&
    !snapshotInstrumentIds.has(membership.instrument_id)
  );
}

function MembershipRow({
  membership,
  snapshotInstrumentIds,
  viewModel,
}: {
  readonly membership: OwnerEquityV2MembershipModel;
  readonly snapshotInstrumentIds: ReadonlySet<string> | null;
  readonly viewModel: StockBetaDashboardWidgetViewModel;
}) {
  const { copy: t } = viewModel;
  const confirmRef = useRef<HTMLButtonElement>(null);
  const confirming = viewModel.disableId === membership.id;
  const pending = viewModel.mutationPending && viewModel.pendingMembershipId === membership.id;
  const disabled = !viewModel.interactionReady || pending;
  const overlapIsolated = isOverlapIsolatedMembership(membership, snapshotInstrumentIds);
  const canRetry =
    membership.lifecycle === "INSUFFICIENT_HISTORY" ||
    (membership.lifecycle === "FAILED" && membership.failure?.retryable === true);
  useEffect(() => {
    if (confirming) confirmRef.current?.focus();
  }, [confirming]);

  return (
    <li
      className={styles["membershipRow"]}
      data-lifecycle={membership.lifecycle}
      data-testid="stock-beta-membership-card"
    >
      <div className={styles["membershipIdentity"]}>
        <strong>{membership.instrument_id}</strong>
        <small>
          {t.generationLabel} {membership.generation}
        </small>
        <small>
          {t.admittedDataDateLabel}: {membership.coverage.last_session ?? t.unknownDataDate}
        </small>
      </div>
      <StatusPill
        label={`${t.lifecycleLabel}: ${lifecycleLabel(membership.lifecycle, t)}`}
        tone={lifecycleTone(membership.lifecycle)}
      />
      <span className={styles["coverage"]}>
        {membership.coverage.observed_sessions}/{membership.coverage.target_observed_sessions} ·{" "}
        {t.minimumCoverageLabel} {membership.coverage.minimum_observed_sessions}
      </span>
      {membership.failure === undefined ? null : (
        <code title={t.failureCodeLabel}>{membership.failure.code}</code>
      )}
      <div className={styles["membershipActions"]}>
        {canRetry ? (
          <button
            disabled={disabled}
            onClick={() => void viewModel.onRetry(membership.id)}
            type="button"
          >
            {pending ? t.retrying : t.retry}
          </button>
        ) : null}
        {membership.lifecycle === "READY" && !overlapIsolated ? (
          <Link href={`/stock-beta/${encodeURIComponent(membership.instrument_id)}`}>
            {t.instrumentDetailLink}
          </Link>
        ) : null}
        {membership.lifecycle === "DISABLED" ? null : (
          <button
            disabled={disabled}
            onClick={() => viewModel.onRequestDisable(membership.id)}
            type="button"
          >
            {t.disable}
          </button>
        )}
      </div>
      {membership.refresh_failure === undefined ? null : (
        <div
          className={styles["refreshFailure"]}
          data-testid="stock-beta-refresh-failure"
          role="status"
        >
          <strong>{t.refreshFailed}</strong>{" "}
          {overlapIsolated ? (
            <>
              <StatusPill label={t.overlapIsolatedLabel} tone="warning" />{" "}
            </>
          ) : null}
          <span>
            {t.refreshRequestedThroughLabel}: {membership.refresh_failure.requested_through}.{" "}
            {membership.refresh_failure.code === "INCREMENTAL_OVERLAP_CHANGED"
              ? `${t.refreshOverlapChanged} `
              : ""}
            {overlapIsolated ? (
              <span data-testid="stock-beta-overlap-isolated">{t.overlapIsolatedNotice}</span>
            ) : (
              t.refreshPreservedData
            )}
          </span>{" "}
          {membership.refresh_failure.code !== "INCREMENTAL_OVERLAP_CHANGED" ||
          membership.refresh_failure.overlap_failure_count === undefined ? null : (
            <span>
              {t.refreshOverlapFailureCountLabel}:{" "}
              {membership.refresh_failure.overlap_failure_count}.{" "}
            </span>
          )}
          {membership.refresh_failure.code === "INCREMENTAL_OVERLAP_CHANGED" ? (
            <span>
              {membership.refresh_failure.first_conflict === undefined ? (
                t.refreshConflictDetailsUnavailable
              ) : (
                <>
                  {t.refreshConflictSessionLabel}:{" "}
                  {membership.refresh_failure.first_conflict.session_date}.{" "}
                  {t.refreshConflictFieldsLabel}:{" "}
                  <code>{membership.refresh_failure.first_conflict.changed_fields.join(", ")}</code>
                </>
              )}
            </span>
          ) : null}{" "}
          <code title={t.failureCodeLabel}>{membership.refresh_failure.code}</code>
        </div>
      )}
      {confirming ? (
        <fieldset className={styles["disableConfirm"]} aria-label={t.disablePrompt}>
          <legend>{t.disablePrompt}</legend>
          <button
            disabled={disabled}
            onClick={() => void viewModel.onConfirmDisable()}
            ref={confirmRef}
            type="button"
          >
            {pending ? t.disabling : t.disableConfirmation}
          </button>
          <button disabled={disabled} onClick={viewModel.onCancelDisable} type="button">
            {t.cancel}
          </button>
        </fieldset>
      ) : null}
    </li>
  );
}

export function MembershipStatusWidget({
  viewModel,
}: {
  readonly viewModel: StockBetaDashboardWidgetViewModel;
}) {
  const { copy: t, memberships, signals } = viewModel;
  const snapshotInstrumentIds: ReadonlySet<string> | null =
    signals === null ? null : new Set(signals.rows.map((row) => row.instrument_id));
  return (
    <WidgetFrame
      status={
        <span>
          {t.totalMembershipsLabel}: {memberships.length}
        </span>
      }
      title={t.membershipStatusHeading}
    >
      {memberships.length === 0 ? (
        <p className={styles["membershipEmpty"]}>{t.emptyMembershipsMessage}</p>
      ) : (
        <ul className={styles["membershipList"]} data-testid="stock-beta-memberships">
          {memberships.map((membership) => (
            <MembershipRow
              key={membership.id}
              membership={membership}
              snapshotInstrumentIds={snapshotInstrumentIds}
              viewModel={viewModel}
            />
          ))}
        </ul>
      )}
    </WidgetFrame>
  );
}
