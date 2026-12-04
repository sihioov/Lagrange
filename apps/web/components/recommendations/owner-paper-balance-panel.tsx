"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { StatusPill } from "@/components/states/status-pill";
import { readOwnerPaperBalance } from "@/lib/api/owner-paper-balance";
import { subscribeToBrowserLogout } from "@/lib/api/browser-lifecycle";
import { ApiProblem } from "@/lib/api/response";
import { useLocale } from "@/lib/i18n/client";
import { recommendationsDictionary } from "@/lib/i18n/dictionaries/recommendations";
import type { OwnerPaperBalance } from "@/lib/products/owner-paper-balance-contracts";

type DisplayValue = Omit<OwnerPaperBalance, "lastSuccess" | "state"> & {
  readonly state: "current" | "stale";
  readonly lastSuccess: NonNullable<OwnerPaperBalance["lastSuccess"]>;
};

export function OwnerPaperBalancePanel({ enabled }: { readonly enabled: boolean }) {
  const { locale } = useLocale();
  const t = recommendationsDictionary[locale];
  const [value, setValue] = useState<DisplayValue | null>(null);
  const [busy, setBusy] = useState(false);
  const [accessLost, setAccessLost] = useState(false);
  const [failed, setFailed] = useState(false);
  const [noBalance, setNoBalance] = useState(false);
  const requestVersion = useRef(0);

  const clearBalance = useCallback((accessWasLost: boolean): void => {
    requestVersion.current += 1;
    setValue(null);
    setBusy(false);
    setAccessLost(accessWasLost);
    setFailed(false);
    setNoBalance(false);
  }, []);

  useEffect(() => subscribeToBrowserLogout(() => clearBalance(true)), [clearBalance]);
  useEffect(() => {
    if (!enabled) clearBalance(false);
  }, [clearBalance, enabled]);

  const read = async (): Promise<void> => {
    if (!enabled || busy) return;
    const version = requestVersion.current + 1;
    requestVersion.current = version;
    setBusy(true);
    setAccessLost(false);
    setFailed(false);
    setNoBalance(false);
    try {
      const next = await readOwnerPaperBalance();
      if (requestVersion.current !== version) return;
      if (next.state === "unavailable" || next.lastSuccess === null) {
        if (value !== null && value.source === next.source) {
          setValue({ ...value, state: "stale" });
          setFailed(true);
        } else {
          setValue(null);
          setNoBalance(true);
        }
      } else {
        setNoBalance(false);
        setValue({
          state: next.state,
          source: next.source,
          lastSuccess: next.lastSuccess,
        });
      }
    } catch (error) {
      if (requestVersion.current !== version) return;
      const accessWasLost =
        error instanceof ApiProblem &&
        (error.status === 401 ||
          error.status === 403 ||
          error.code === "OWNER_PAPER_BALANCE_DISABLED");
      if (accessWasLost) {
        clearBalance(true);
      } else {
        setValue((previous) => (previous === null ? null : { ...previous, state: "stale" }));
        setFailed(true);
      }
    } finally {
      if (requestVersion.current === version) setBusy(false);
    }
  };

  const timestamp = (value: string): string =>
    `${new Intl.DateTimeFormat(locale, {
      dateStyle: "medium",
      timeStyle: "medium",
      timeZone: "Asia/Seoul",
    }).format(new Date(value))} KST`;
  const money = (value: string): string =>
    new Intl.NumberFormat(locale, {
      style: "currency",
      currency: "KRW",
      maximumFractionDigits: 0,
    }).format(BigInt(value));
  const quantity = (value: string): string => new Intl.NumberFormat(locale).format(BigInt(value));
  const visibleValue = enabled ? value : null;

  return (
    <section aria-labelledby="owner-paper-balance-title" className="workflow-panel">
      <div className="section-heading">
        <div>
          <p className="eyebrow">{t.paperBalanceEyebrow}</p>
          <h2 id="owner-paper-balance-title">{t.paperBalanceHeading}</h2>
        </div>
        <button disabled={!enabled || busy} onClick={() => void read()} type="button">
          {busy ? t.paperBalanceReading : t.paperBalanceRead}
        </button>
      </div>
      <p>{t.paperBalanceHelp}</p>
      {!enabled ? <p role="status">{t.paperBalanceDisabled}</p> : null}
      {accessLost ? <p role="alert">{t.paperBalanceAccessLost}</p> : null}
      {failed ? <p role="alert">{t.paperBalanceFailure}</p> : null}
      {noBalance ? <p role="alert">{t.paperBalanceNoBalance}</p> : null}
      {visibleValue === null ? (
        enabled && !failed && !accessLost && !noBalance ? (
          <p role="status">{t.paperBalanceNotRead}</p>
        ) : null
      ) : (
        <div aria-live="polite">
          <StatusPill
            label={visibleValue.state === "stale" ? t.paperBalanceStale : t.paperBalanceCurrent}
            tone={visibleValue.state === "stale" ? "warning" : "success"}
          />
          <dl>
            <div>
              <dt>{t.paperBalanceSource}</dt>
              <dd>
                {visibleValue.source === "fixture" ? t.paperBalanceFixture : t.paperBalanceKisVts}
              </dd>
            </div>
            <div>
              <dt>{t.paperBalanceObservedAt}</dt>
              <dd>{timestamp(visibleValue.lastSuccess.observedAt)}</dd>
            </div>
            <div>
              <dt>{t.paperBalanceDeposit}</dt>
              <dd>{money(visibleValue.lastSuccess.depositKrw)}</dd>
            </div>
          </dl>
          {visibleValue.lastSuccess.holdings.length === 0 ? (
            <p>{t.paperBalanceEmptyHoldings}</p>
          ) : (
            <table>
              <caption>{t.paperBalanceHoldings}</caption>
              <thead>
                <tr>
                  <th scope="col">{t.paperBalanceCode}</th>
                  <th scope="col">{t.paperBalanceName}</th>
                  <th scope="col">{t.paperBalanceQuantity}</th>
                  <th scope="col">{t.paperBalanceOrderableQuantity}</th>
                </tr>
              </thead>
              <tbody>
                {visibleValue.lastSuccess.holdings.map((holding, index) => (
                  <tr key={`${holding.code}-${index}`}>
                    <td>{holding.code}</td>
                    <td>{holding.name}</td>
                    <td>{quantity(holding.quantity)}</td>
                    <td>{quantity(holding.orderableQuantity)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </section>
  );
}
