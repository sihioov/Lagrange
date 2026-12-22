import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import {
  DailyItemsTable,
  formatAllocationPercent,
  formatSessionDate,
  OwnerEquityDailyPanel,
  statusText,
  statusTone,
} from "@/components/stock-beta/owner-equity-daily-panel";
import { ownerEquityDailyDictionary } from "@/lib/i18n/dictionaries/owner-equity-daily";
import {
  type OwnerEquityDailyItemModel,
  type OwnerEquityDailyStateModel,
  ownerEquityDailyStatusSchema,
  ownerEquityDailyWaitingReasonSchema,
} from "@/lib/products/owner-equity-daily-contracts";

function syntheticBcfItems(): readonly OwnerEquityDailyItemModel[] {
  return [
    {
      instrument_id: "000001.KRX",
      display_name: "Synthetic Stock A",
      rank: 1,
      condition: "Neutral",
      reason: "CONDITION_NOT_BULLISH",
      recommendation_order: null,
      target_weight_bps: 0,
      return_20: 0.015,
      sma_20: 100.5,
      sma_60: 101.2,
      volatility_120: 0.24,
      membership_id: "00000000-0000-4000-8000-000000001001",
      generation_id: "00000000-0000-4000-8000-000000002001",
      generation: 1,
    },
    {
      instrument_id: "000002.KRX",
      display_name: "Synthetic Stock B",
      rank: 2,
      condition: "Bullish",
      reason: "SELECTED",
      recommendation_order: 1,
      target_weight_bps: 2_000,
      return_20: 0.095,
      sma_20: 112.4,
      sma_60: 104.1,
      volatility_120: 0.21,
      membership_id: "00000000-0000-4000-8000-000000001002",
      generation_id: "00000000-0000-4000-8000-000000002002",
      generation: 2,
    },
    {
      instrument_id: "000006.KRX",
      display_name: null,
      rank: 6,
      condition: "Bullish",
      reason: "SELECTED",
      recommendation_order: 3,
      target_weight_bps: 2_000,
      return_20: 0.042,
      sma_20: 108.0,
      sma_60: 103.5,
      volatility_120: 0.31,
      membership_id: "00000000-0000-4000-8000-000000001006",
      generation_id: "00000000-0000-4000-8000-000000002006",
      generation: 1,
    },
  ];
}

describe("Owner equity daily surface (D-08 / #169)", () => {
  it("formats basis-point weights into fixed two-decimal percentages for en and ko", () => {
    for (const locale of ["en", "ko"] as const) {
      expect(formatAllocationPercent(0 / 10_000, locale)).toBe("0.00%");
      expect(formatAllocationPercent(2_000 / 10_000, locale)).toBe("20.00%");
      expect(formatAllocationPercent(4_000 / 10_000, locale)).toBe("40.00%");
      expect(formatAllocationPercent(10_000 / 10_000, locale)).toBe("100.00%");
    }
  });

  it("renders selected and excluded item tables with exact percentages, order, and code fallback", () => {
    const items = syntheticBcfItems();
    const enMarkup = renderToStaticMarkup(
      <DailyItemsTable
        items={items}
        locale="en"
        title={ownerEquityDailyDictionary.en.selectedHeading}
      />,
    ).replaceAll("<!-- -->", "");

    expect(enMarkup).toContain("<caption>Selected stocks</caption>");
    expect(enMarkup).toContain('data-selected="true"');
    expect(enMarkup).toContain('data-selected="false"');
    expect(enMarkup).toContain("Synthetic Stock B");
    expect(enMarkup).toContain("000002.KRX");
    expect(enMarkup).toContain("#1");
    expect(enMarkup).toContain("20.00%");
    expect(enMarkup).toContain("0.00%");
    expect(enMarkup).toContain("#3");
    expect(enMarkup).toContain("—");
    expect(enMarkup).toContain(">000006.KRX</span>");
    expect(enMarkup).toContain("Selected by the v1 ranking rule");
    expect(enMarkup).toContain("Did not meet the bullish conditions");
    expect(enMarkup).toContain("00000000-0000-4000-8000-000000001002");

    const koMarkup = renderToStaticMarkup(
      <DailyItemsTable
        items={items}
        locale="ko"
        title={ownerEquityDailyDictionary.ko.selectedHeading}
      />,
    ).replaceAll("<!-- -->", "");
    expect(koMarkup).toContain("<caption>선정 종목</caption>");
    expect(koMarkup).toContain("20.00%");
    expect(koMarkup).toContain("v1 순위 규칙에 따라 선정");
    expect(koMarkup).toContain("상승 조건을 통과하지 못함");
  });

  it("renders initial panel shell with landmarks, disabled pre-load toggle, and localized en/ko copy", () => {
    for (const locale of ["en", "ko"] as const) {
      const t = ownerEquityDailyDictionary[locale];
      const markup = renderToStaticMarkup(
        <OwnerEquityDailyPanel locale={locale} memberships={[]} sessionKey="owner-1:2000000000" />,
      ).replaceAll("<!-- -->", "");

      expect(markup).toContain('aria-busy="true"');
      expect(markup).toContain("<section");
      expect(markup).toContain("aria-labelledby=");
      expect(markup).toContain(`>${t.heading}</h2>`);
      expect(markup).toContain(t.modelOnlyNotice);
      expect(markup).toContain(t.enabledLabel);
      expect(markup).toContain('type="checkbox"');
      expect(markup).toContain('disabled=""');
      expect(markup).toContain('role="status"');
      expect(markup).toContain(t.refreshingLabel);
      expect(markup).toContain(t.historyLabel);
      expect(markup).toContain(t.choosePublication);
    }
  });

  it("maps every Daily status and #169 waiting reason to distinct localized copy and prior-date labels", () => {
    const priorDate = "2026-12-15";
    for (const locale of ["en", "ko"] as const) {
      const t = ownerEquityDailyDictionary[locale];
      const formattedPrior = formatSessionDate(priorDate, locale);
      expect(t.lastPublicationLabel(formattedPrior)).toContain(formattedPrior);

      for (const status of ownerEquityDailyStatusSchema.options) {
        const state: OwnerEquityDailyStateModel = {
          session_date: "2026-12-16",
          enabled: status !== "off",
          status,
          waiting_reason: status === "waiting_for_inputs" ? "snapshot_missing" : null,
          active_count: 2,
          ready_count: 2,
          cutoff_at: "2026-12-16T09:30:00Z",
          latest_publication:
            status === "published"
              ? {
                  publication_id: "00000000-0000-4000-8000-000000008001",
                  session_date: "2026-12-16",
                  published_at: "2026-12-16T07:45:00Z",
                  evaluated_count: 2,
                  selected_count: 1,
                  cash_weight_bps: 8_000,
                }
              : null,
        };
        const text = statusText(state, locale);
        expect(text.trim().length, `${locale}.${status}`).toBeGreaterThan(0);
        expect(["success", "warning", "error", "neutral"]).toContain(statusTone(status));
        if (status === "published" || status === "missed") {
          expect(text).toContain(formatSessionDate("2026-12-16", locale));
        }
      }

      const waitingMessages = ownerEquityDailyWaitingReasonSchema.options.map(
        (reason) => t.waitingReasonMessages[reason],
      );
      expect(new Set(waitingMessages).size).toBe(
        ownerEquityDailyWaitingReasonSchema.options.length,
      );

      const expectedSessionMarker =
        locale === "en" ? "latest settled trading session (T-1)" : "직전 확정 거래일(T-1)";
      expect(t.statusWaiting).toContain(expectedSessionMarker);
      for (const reason of [
        "ready_bars_pending",
        "snapshot_missing",
        "snapshot_generation_mismatch",
        "snapshot_version_unsupported",
        "snapshot_verification_failed",
      ] as const) {
        expect(t.waitingReasonMessages[reason], `${locale}.${reason}`).toContain(
          expectedSessionMarker,
        );
      }
      expect(t.waitingReasonMessages.ready_bars_pending).toMatch(
        locale === "en" ? /overlap conflicts.*isolated/i : /겹침 충돌.*격리/,
      );
      for (const message of [t.statusWaiting, ...waitingMessages]) {
        expect(message).not.toMatch(
          /today's bars|approved bars through today|오늘 거래일 일봉|당일 일봉/,
        );
      }
    }
  });
});
