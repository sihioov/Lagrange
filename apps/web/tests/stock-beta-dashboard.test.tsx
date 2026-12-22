import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { StockBetaSelectionProvider } from "@/components/stock-beta/dashboard/selection-provider";
import {
  renderStockBetaDashboardGrid,
  StockBetaDashboard,
} from "@/components/stock-beta/dashboard/stock-beta-dashboard";
import type { StockBetaDashboardViewModel } from "@/components/stock-beta/dashboard/types";
import {
  defineStockBetaDashboardCatalog,
  stockBetaDashboardArchitecture,
  stockBetaDashboardCatalog,
} from "@/components/stock-beta/dashboard/widget-registry";
import {
  isOverlapIsolatedMembership,
  MembershipStatusWidget,
} from "@/components/stock-beta/dashboard/widgets/membership-status-widget";
import { stockBetaDetailArchitecture } from "@/components/stock-beta/detail/widget-registry";
import {
  defineStockBetaWidgetArchitecture,
  stockBetaWidgetConfiguration,
  validateStockBetaWidgetArchitecture,
} from "@/components/stock-beta/shared/widget-types";
import { stockBetaDictionary } from "@/lib/i18n/dictionaries/stock-beta";
import type {
  OwnerEquityV2LatestSignalsModel,
  OwnerEquityV2Lifecycle,
  OwnerEquityV2MembershipListModel,
} from "@/lib/products/equity-signals-contracts";
import {
  ownerEquityV2LatestSignalsSchema,
  ownerEquityV2MembershipListSchema,
  ownerEquityV2SignalSchema,
} from "@/lib/products/equity-signals-contracts";

const SHA = `sha256:${"b".repeat(64)}`;
const BASE_TIME = "2026-08-30T06:00:00Z";
const LIFECYCLE_COVERAGE: Record<OwnerEquityV2Lifecycle, number> = {
  BACKFILLING: 80,
  DISABLED: 261,
  FAILED: 40,
  INSUFFICIENT_HISTORY: 40,
  MATERIALIZING: 200,
  READY: 261,
  REQUESTED: 0,
  VALIDATING: 20,
};

function uuidFromNumber(value: number): string {
  return `00000000-0000-4000-8000-${String(value).padStart(12, "0")}`;
}

function instrumentId(index: number): string {
  return `${String(index + 1).padStart(6, "0")}.KRX`;
}

function signal(index: number) {
  return ownerEquityV2SignalSchema.parse({
    average_trading_value_20: 1_000_000.1234 + index,
    average_volume_20: 25_000.6789 + index,
    condition: index % 3 === 0 ? "BULLISH" : index % 3 === 1 ? "NEUTRAL" : "BEARISH",
    generation: 7,
    instrument_id: instrumentId(index),
    max_drawdown_120: -0.3456 - index / 1_000,
    rank: index + 1,
    return_120: 0.4567 - index / 100,
    return_20: 0.1234 + index / 10_000,
    return_60: 0.2345 + index / 10_000,
    score: 1.2345 + index / 10,
    sma_20: 101.2345 + index,
    sma_60: 99.8765 + index,
    volatility_120: 0.3456 + index / 1_000,
    volatility_20: 0.1234 + index / 1_000,
    volatility_60: 0.2345 + index / 1_000,
    volume_ratio_20_60: 1.1111 + index / 1_000,
  });
}

function latestFor(rowCount: number): OwnerEquityV2LatestSignalsModel {
  const rows = Array.from({ length: rowCount }, (_, index) => signal(index));
  return ownerEquityV2LatestSignalsSchema.parse({
    snapshot: {
      as_of: "2026-08-29",
      published_at: BASE_TIME,
      row_count: rowCount,
      snapshot_id: uuidFromNumber(601),
      universe_sha256: SHA,
    },
    rows,
    top5: rows.slice(0, 5),
  });
}

function membershipFor(index: number, lifecycle: OwnerEquityV2Lifecycle) {
  const materialized = lifecycle === "READY" || lifecycle === "DISABLED";
  return ownerEquityV2MembershipListSchema.shape.memberships.element.parse({
    coverage: {
      ...(materialized ? { first_session: "2025-08-01", last_session: "2026-08-29" } : {}),
      minimum_observed_sessions: 121,
      observed_sessions: LIFECYCLE_COVERAGE[lifecycle],
      target_observed_sessions: 261,
    },
    ...(lifecycle === "FAILED"
      ? { failure: { code: "OWNER_EQUITY_PREPARATION_FAILED", retryable: true } }
      : {}),
    ...(lifecycle === "DISABLED" ? { disabled_at: "2026-09-02T06:00:00Z" } : {}),
    generation: materialized ? 7 : 0,
    id: uuidFromNumber(index + 701),
    instrument_id: instrumentId(index),
    lifecycle,
    requested_at: BASE_TIME,
    updated_at: BASE_TIME,
  });
}

function membershipsFor(
  lifecycles: readonly OwnerEquityV2Lifecycle[] = ["READY"],
): OwnerEquityV2MembershipListModel {
  const memberships = lifecycles.map((lifecycle, index) => membershipFor(index, lifecycle));
  const active = memberships.filter((membership) => membership.lifecycle !== "DISABLED").length;
  return ownerEquityV2MembershipListSchema.parse({
    memberships,
    policy: {
      active_instruments: active,
      max_active_instruments: 100,
      minimum_observed_sessions: 121,
      remaining_capacity: 100 - active,
      target_observed_sessions: 261,
    },
  });
}

function dashboardViewModel(
  signals: OwnerEquityV2LatestSignalsModel | null,
  list: OwnerEquityV2MembershipListModel = membershipsFor(),
  overrides: Partial<StockBetaDashboardViewModel> = {},
): StockBetaDashboardViewModel {
  return {
    actionError: null,
    actionMessage: null,
    busy: false,
    copy: stockBetaDictionary.en,
    disableId: null,
    inputError: null,
    instrumentCode: "",
    locale: "en",
    memberships: list.memberships,
    mutationPending: false,
    interactionReady: true,
    onAdd: async () => undefined,
    onCancelDisable: () => undefined,
    onConfirmDisable: async () => undefined,
    onInstrumentCodeChange: () => undefined,
    onRequestDisable: () => undefined,
    onRetry: async () => undefined,
    pendingMembershipId: null,
    policy: list.policy,
    pollError: false,
    signalState: signals === null ? { kind: "not-ready" } : { kind: "ready" },
    signals,
    ...overrides,
  };
}

function renderedRowIds(markup: string): string[] {
  return [...markup.matchAll(/data-testid="stock-beta-row-([^"]+)"/g)].flatMap((match) =>
    match[1] === undefined ? [] : [match[1]],
  );
}

function expectNoLegacyEvidence(markup: string): void {
  for (const marker of [
    "artifact_content_sha256",
    "condition_reasons",
    "factor_explanations",
    "instrument_name",
    "selection_reason",
    "vendor_snapshot",
  ]) {
    expect(markup).not.toContain(marker);
  }
}

function renderedWidgetTag(markup: string, widgetId: string): string {
  const tag = new RegExp(`<div(?=[^>]*data-testid="stock-beta-widget-${widgetId}")[^>]*>`).exec(
    markup,
  )?.[0];
  if (tag === undefined) throw new Error(`widget ${widgetId} was not rendered`);
  return tag;
}

function renderedWidgetIds(markup: string): string[] {
  return [...markup.matchAll(/data-widget-id="([^"]+)"/g)].flatMap((match) =>
    match[1] === undefined ? [] : [match[1]],
  );
}

function OptionalRendererProbe({ viewModel }: { readonly viewModel: StockBetaDashboardViewModel }) {
  return (
    <p data-testid="stock-beta-optional-renderer-probe">{viewModel.policy.remaining_capacity}</p>
  );
}

describe("stock-beta V2 dashboard composition", () => {
  it("derives V2 IDs, required regions, and responsive placements from catalog order", () => {
    expect(validateStockBetaWidgetArchitecture(stockBetaDashboardArchitecture)).toEqual([]);
    expect(stockBetaDashboardCatalog.map((entry) => entry.id)).toEqual([
      "signal-profile",
      "signal-state",
      "ranked-signals",
      "signal-decomposition",
      "condition-matrix",
      "snapshot-tape",
      "universe-management",
      "membership-status",
      "policy-boundary",
      "provenance",
      "current-quote",
    ]);
    expect(stockBetaDashboardArchitecture.requiredWidgetIds).toEqual([
      "signal-profile",
      "ranked-signals",
      "signal-decomposition",
      "condition-matrix",
      "snapshot-tape",
      "universe-management",
      "membership-status",
      "policy-boundary",
      "provenance",
    ]);
    expect(stockBetaDashboardArchitecture.layout.desktop.map((placement) => placement.id)).toEqual([
      "signal-profile",
      "signal-state",
      "ranked-signals",
      "signal-decomposition",
      "condition-matrix",
      "snapshot-tape",
      "universe-management",
      "membership-status",
      "policy-boundary",
      "provenance",
      "current-quote",
    ]);
    expect(
      stockBetaDashboardArchitecture.layout.desktop.filter((placement) =>
        [
          "ranked-signals",
          "signal-profile",
          "signal-decomposition",
          "condition-matrix",
          "snapshot-tape",
        ].includes(placement.id),
      ),
    ).toMatchObject([
      { id: "signal-profile", column: 1, columnSpan: 12, row: 1 },
      { id: "ranked-signals", column: 1, columnSpan: 6, row: 2 },
      { id: "signal-decomposition", column: 7, columnSpan: 6, row: 2 },
      { id: "condition-matrix", column: 1, columnSpan: 3, row: 3 },
      { id: "snapshot-tape", column: 4, columnSpan: 9, row: 3 },
    ]);
    expect(
      stockBetaDashboardArchitecture.layout.desktop
        .filter((placement) => placement.empty.visible)
        .map((placement) => placement.id),
    ).toEqual([
      "signal-profile",
      "signal-state",
      "universe-management",
      "membership-status",
      "policy-boundary",
      "current-quote",
    ]);
  });

  it.each([0, 31, 100])(
    "renders the V2 dashboard for %s rows without a fixed capacity",
    (rowCount) => {
      const data = latestFor(rowCount);
      const markup = renderToStaticMarkup(
        <StockBetaDashboard viewModel={dashboardViewModel(data)} />,
      );
      const tableBody = markup.match(/<tbody>([\s\S]*?)<\/tbody>/)?.[1] ?? "";

      expect(markup).toContain(`data-has-snapshot="true"`);
      expect(markup).toContain(`data-testid="stock-beta-widget-ranked-signals"`);
      if (rowCount === 0) {
        expect(markup).not.toContain('data-testid="stock-beta-rank-table"');
        expect(renderedRowIds(markup)).toEqual([]);
      } else {
        expect(tableBody.match(/<tr\b/g) ?? []).toHaveLength(rowCount);
        expect(renderedRowIds(markup)).toEqual(data.rows.map((row) => row.instrument_id));
        expect(markup).toContain(instrumentId(rowCount - 1));
      }
      expect(markup).not.toMatch(/30[- ]row/);
      expectNoLegacyEvidence(markup);
    },
  );

  it("renders exact V2 signal values in selected profile and decomposition widgets", () => {
    const data = latestFor(1);
    const row = data.rows[0];
    if (row === undefined) throw new Error("fixture row missing");
    const markup = renderToStaticMarkup(
      <StockBetaDashboard viewModel={dashboardViewModel(data)} />,
    );

    expect(markup).toContain(row.instrument_id);
    expect(markup).toContain(`Generation ${row.generation}`);
    expect(markup).toContain(`data-raw-value="${row.score}"`);
    const metricKeys = [
      "return_20",
      "return_60",
      "return_120",
      "volatility_20",
      "volatility_60",
      "volatility_120",
      "max_drawdown_120",
      "average_volume_20",
      "volume_ratio_20_60",
      "average_trading_value_20",
    ] as const;
    expect(metricKeys.filter((key) => !markup.includes(`data-metric-key="${key}"`))).toEqual([]);
    expectNoLegacyEvidence(markup);
  });

  it("keeps the initial selection synchronized across rank, preview, matrix, and decomposition", () => {
    const data = latestFor(31);
    const selected = data.top5[0];
    if (selected === undefined) throw new Error("fixture selection missing");
    const markup = renderToStaticMarkup(
      <StockBetaDashboard viewModel={dashboardViewModel(data)} />,
    );
    const escapedId = selected.instrument_id.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

    expect(markup).toMatch(
      new RegExp(
        `data-selected="true"[^>]*data-testid="stock-beta-row-${escapedId}"|data-testid="stock-beta-row-${escapedId}"[^>]*data-selected="true"`,
      ),
    );
    expect(markup).toContain(`data-selected-instrument="${selected.instrument_id}"`);
    expect(markup).toContain(`data-testid="stock-beta-matrix-${selected.instrument_id}"`);
    expect(markup).toContain(`data-testid="stock-beta-signal-decomposition"`);
    expect(markup).toContain(`>${selected.instrument_id}<`);
    expect(markup).toContain(`data-testid="stock-beta-tape-${selected.instrument_id}"`);

    for (const relativePath of [
      "widgets/condition-matrix-widget.tsx",
      "widgets/ranked-signals-widget.tsx",
      "widgets/signal-decomposition-widget.tsx",
      "widgets/signal-preview-widget.tsx",
    ]) {
      const source = readFileSync(
        join(process.cwd(), "components/stock-beta/dashboard", relativePath),
        "utf8",
      );
      expect(source).toContain("useStockBetaSelection");
    }
  });

  it("presents every V2 membership lifecycle, coverage, retry, and disable boundary", () => {
    const lifecycles: readonly OwnerEquityV2Lifecycle[] = [
      "REQUESTED",
      "VALIDATING",
      "BACKFILLING",
      "MATERIALIZING",
      "READY",
      "INSUFFICIENT_HISTORY",
      "FAILED",
      "DISABLED",
    ];
    const list = membershipsFor(lifecycles);
    const markup = renderToStaticMarkup(
      <StockBetaDashboard
        viewModel={dashboardViewModel(null, list, {
          busy: true,
          pollError: true,
        })}
      />,
    );

    for (const lifecycle of lifecycles) {
      expect(markup).toContain(`data-lifecycle="${lifecycle}"`);
    }
    for (const label of [
      "Requested",
      "Validating",
      "Backfilling",
      "Materializing",
      "Ready",
      "Insufficient history",
      "Failed",
      "Disabled",
    ]) {
      expect(markup).toContain(label);
    }
    expect(markup).toContain("0/261");
    expect(markup).toContain("261/261");
    expect(markup).toContain("OWNER_EQUITY_PREPARATION_FAILED");
    expect(markup.match(/>Retry<\/button>/g) ?? []).toHaveLength(2);
    expect(markup.match(/>Open detail<\/a>/g) ?? []).toHaveLength(1);
    expect(markup.match(/>Disable<\/button>/g) ?? []).toHaveLength(7);
    expect(markup).toContain(stockBetaDictionary.en.pollingMessage);
    expect(markup).toContain(stockBetaDictionary.en.pollErrorMessage);
    expect(markup).not.toContain('data-testid="stock-beta-rank-table"');
    expect(markup).toContain("000001.KRX</strong>");
  });

  it("keeps the chart profile visible with an explicit unavailable state and no stale data", () => {
    const stale = signal(30);
    const markup = renderToStaticMarkup(
      <StockBetaDashboard
        viewModel={dashboardViewModel(null, membershipsFor([]), {
          signalState: { kind: "unavailable" },
        })}
      />,
    );

    expect(markup).toContain('data-has-snapshot="false"');
    expect(markup).toContain(stockBetaDictionary.en.signalUnavailableMessage);
    expect(markup).toContain('data-testid="stock-beta-widget-signal-profile"');
    expect(markup).toContain(stockBetaDictionary.en.signalProfileHeading);
    expect(markup).toContain('data-state="blocked"');
    expect(markup).not.toContain('data-testid="stock-beta-price-chart"');
    expect(markup).not.toContain(stale.instrument_id);
    for (const widgetId of [
      "ranked-signals",
      "signal-decomposition",
      "condition-matrix",
      "snapshot-tape",
      "provenance",
    ]) {
      expect(markup).not.toContain(`data-testid="stock-beta-widget-${widgetId}"`);
    }
  });

  it("shows the typed signal failure in the visible chart profile shell", () => {
    const code = "OWNER_EQUITY_SIGNAL_REQUEST_FAILED";
    const markup = renderToStaticMarkup(
      <StockBetaDashboard
        viewModel={dashboardViewModel(null, membershipsFor([]), {
          signalState: { kind: "error", code },
        })}
      />,
    );

    expect(markup).toContain('data-testid="stock-beta-widget-signal-profile"');
    expect(markup).toContain(stockBetaDictionary.en.signalProfileHeading);
    expect(markup).toContain('data-state="error"');
    expect(markup).toContain(stockBetaDictionary.en.requestFailure(code));
    expect(markup).toContain('role="alert"');
    expect(markup).not.toContain('data-testid="stock-beta-price-chart"');
  });

  it("uses catalog reorder for DOM order and derives compatibility placement variables", () => {
    const catalogEntry = (id: string) => {
      const entry = stockBetaDashboardCatalog.find((candidate) => candidate.id === id);
      if (entry === undefined) throw new Error(`catalog entry ${id} was not found`);
      return entry;
    };
    const universe = catalogEntry("universe-management");
    const membership = catalogEntry("membership-status");
    const signalState = catalogEntry("signal-state");
    const reorderedCatalog = defineStockBetaDashboardCatalog([
      universe,
      {
        ...signalState,
        placements: {
          ...signalState.placements,
          desktop: {
            ...signalState.placements.desktop,
            empty: {
              ...signalState.placements.desktop.empty,
              column: 8,
              columnSpan: 5,
              row: 7,
            },
          },
        },
      },
      {
        ...membership,
        placements: {
          ...membership.placements,
          desktop: {
            ...membership.placements.desktop,
            empty: {
              ...membership.placements.desktop.empty,
              column: 1,
              columnSpan: 12,
              row: 6,
            },
          },
        },
      },
      ...stockBetaDashboardCatalog.filter(
        (entry) =>
          entry.id !== "universe-management" &&
          entry.id !== "signal-state" &&
          entry.id !== "membership-status",
      ),
    ]);
    const reorderedArchitecture = defineStockBetaWidgetArchitecture(reorderedCatalog);
    const viewModel = dashboardViewModel(null);
    const defaultMarkup = renderToStaticMarkup(
      <StockBetaSelectionProvider rows={[]}>
        {renderStockBetaDashboardGrid(stockBetaDashboardArchitecture, viewModel)}
      </StockBetaSelectionProvider>,
    );
    const reorderedMarkup = renderToStaticMarkup(
      <StockBetaSelectionProvider rows={[]}>
        {renderStockBetaDashboardGrid(reorderedArchitecture, viewModel)}
      </StockBetaSelectionProvider>,
    );
    const defaultSignalState = renderedWidgetTag(defaultMarkup, "signal-state");
    const reorderedSignalState = renderedWidgetTag(reorderedMarkup, "signal-state");

    expect(renderedWidgetIds(defaultMarkup).slice(0, 3)).toEqual([
      "signal-profile",
      "signal-state",
      "universe-management",
    ]);
    expect(renderedWidgetIds(reorderedMarkup).slice(0, 3)).toEqual([
      "universe-management",
      "signal-state",
      "membership-status",
    ]);
    expect(defaultSignalState).toContain("--desktop-grid-column:1");
    expect(defaultSignalState).toContain("--desktop-grid-column-span:12");
    expect(defaultSignalState).toContain("--desktop-grid-row:2");
    expect(defaultSignalState).toContain("--desktop-order:1");
    expect(reorderedSignalState).toContain("--desktop-grid-column:8");
    expect(reorderedSignalState).toContain("--desktop-grid-column-span:5");
    expect(reorderedSignalState).toContain("--desktop-grid-row:7");
    expect(reorderedSignalState).toContain("--desktop-order:1");
    expect(reorderedSignalState).not.toBe(defaultSignalState);
  });

  it("removes an optional widget from the real StockBetaDashboard render via architecture only", () => {
    const viewModel = dashboardViewModel(null);
    const baselineMarkup = renderToStaticMarkup(<StockBetaDashboard viewModel={viewModel} />);
    const catalogWithoutSignalState = defineStockBetaDashboardCatalog(
      stockBetaDashboardCatalog.filter((entry) => entry.id !== "signal-state"),
    );
    const architectureWithoutSignalState =
      defineStockBetaWidgetArchitecture(catalogWithoutSignalState);
    const removedMarkup = renderToStaticMarkup(
      <StockBetaSelectionProvider rows={[]}>
        {renderStockBetaDashboardGrid(architectureWithoutSignalState, viewModel)}
      </StockBetaSelectionProvider>,
    );

    expect(architectureWithoutSignalState.requiredWidgetIds).toEqual(
      stockBetaDashboardArchitecture.requiredWidgetIds,
    );
    expect(baselineMarkup).toContain('data-testid="stock-beta-widget-signal-state"');
    expect(removedMarkup).not.toContain('data-testid="stock-beta-widget-signal-state"');
    expect(removedMarkup).toContain('data-testid="stock-beta-widget-signal-profile"');
    expect(removedMarkup).toContain(stockBetaDictionary.en.notReadyMessage);
  });

  it("adds an optional widget to the real StockBetaDashboard with metadata-driven placement", () => {
    const desktopRow =
      Math.max(...stockBetaDashboardArchitecture.layout.desktop.map((placement) => placement.row)) +
      1;
    const tabletRow =
      Math.max(...stockBetaDashboardArchitecture.layout.tablet.map((placement) => placement.row)) +
      1;
    const optionalEntry = {
      id: "optional-renderer-probe",
      component: OptionalRendererProbe,
      required: false,
      placements: {
        desktop: {
          size: "full",
          column: 2,
          columnSpan: 10,
          row: desktopRow,
          visible: true,
          empty: { column: 1, columnSpan: 12, row: desktopRow, visible: true },
        },
        tablet: {
          size: "large",
          column: 3,
          columnSpan: 8,
          row: tabletRow,
          visible: true,
          empty: { column: 1, columnSpan: 12, row: tabletRow, visible: true },
        },
      },
    } as const;
    const catalogWithOptionalWidget = defineStockBetaDashboardCatalog([
      ...stockBetaDashboardCatalog,
      optionalEntry,
    ]);
    const architectureWithOptionalWidget =
      defineStockBetaWidgetArchitecture(catalogWithOptionalWidget);
    const data = latestFor(1);
    const initialSelectedInstrumentId = data.rows[0]?.instrument_id;
    if (initialSelectedInstrumentId === undefined) throw new Error("fixture selection missing");
    const markup = renderToStaticMarkup(
      <StockBetaSelectionProvider
        initialSelectedInstrumentId={initialSelectedInstrumentId}
        rows={data.rows}
      >
        {renderStockBetaDashboardGrid(architectureWithOptionalWidget, dashboardViewModel(data))}
      </StockBetaSelectionProvider>,
    );
    const optionalWidgetTag = renderedWidgetTag(markup, optionalEntry.id);

    expect(architectureWithOptionalWidget.requiredWidgetIds).toEqual(
      stockBetaDashboardArchitecture.requiredWidgetIds,
    );
    expect(renderedWidgetIds(markup).at(-1)).toBe(optionalEntry.id);
    expect(markup).toContain('data-testid="stock-beta-optional-renderer-probe"');
    expect(optionalWidgetTag).toContain("--desktop-grid-column:2");
    expect(optionalWidgetTag).toContain("--desktop-grid-column-span:10");
    expect(optionalWidgetTag).toContain(`--desktop-grid-row:${desktopRow}`);
    expect(optionalWidgetTag).toContain(`--desktop-order:${stockBetaDashboardCatalog.length}`);
    expect(optionalWidgetTag).toContain("--tablet-grid-column:3");
    expect(optionalWidgetTag).toContain("--tablet-grid-column-span:8");
    expect(optionalWidgetTag).toContain(`--tablet-grid-row:${tabletRow}`);
    expect(optionalWidgetTag).toContain(`--tablet-order:${stockBetaDashboardCatalog.length}`);
    expect(optionalWidgetTag).toContain('data-mobile-visible="false"');
  });

  it("keeps widget-specific CSS free of grid placement rules", () => {
    const css = readFileSync(
      join(process.cwd(), "components/stock-beta/dashboard/dashboard.module.css"),
      "utf8",
    );
    const widgetSpecificBlocks =
      css.match(/\.dashboardWidget\[data-widget-id=[^\]]+\][^{]*\{[^}]*\}/g) ?? [];

    expect(css).toContain("grid-column: var(--desktop-grid-column)");
    expect(css).toContain("grid-column: var(--tablet-grid-column)");
    expect(widgetSpecificBlocks.some((block) => /grid-(?:column|row)|\border:/.test(block))).toBe(
      false,
    );
  });

  it("keeps V2 dashboard/detail configuration serializable and widgets free of direct fetches", () => {
    const dashboardConfiguration = stockBetaWidgetConfiguration(stockBetaDashboardArchitecture);
    const detailConfiguration = stockBetaWidgetConfiguration(stockBetaDetailArchitecture);
    for (const configuration of [dashboardConfiguration, detailConfiguration]) {
      expect(JSON.parse(JSON.stringify(configuration))).toEqual(configuration);
      expect(JSON.stringify(configuration)).not.toContain("component");
    }

    const dashboardRoot = join(process.cwd(), "components/stock-beta/dashboard");
    const widgetFiles = readdirSync(join(dashboardRoot, "widgets"), { withFileTypes: true })
      .filter((entry) => entry.isFile() && entry.name.endsWith(".tsx"))
      .map((entry) => join(dashboardRoot, "widgets", entry.name));
    for (const file of widgetFiles) {
      const source = readFileSync(file, "utf8");
      expect(source).not.toMatch(/\bfetch\s*\(/);
      expect(source).not.toMatch(/getOwnerEquityV2|screenOwnerEquityV2/);
    }
  });

  it("keeps only interactive V2 controls behind the client boundary", () => {
    const dashboardRoot = join(process.cwd(), "components/stock-beta/dashboard");
    const clientFiles = [
      "column-visibility-control.tsx",
      "instrument-search.tsx",
      "selection-provider.tsx",
      "widgets/condition-matrix-widget.tsx",
      "widgets/membership-status-widget.tsx",
      "widgets/ranked-signals-widget.tsx",
      "widgets/signal-decomposition-widget.tsx",
      "widgets/signal-preview-widget.tsx",
      "widgets/universe-management-widget.tsx",
    ];
    const dashboardFiles = [
      ...readdirSync(dashboardRoot, { withFileTypes: true })
        .filter((entry) => entry.isFile() && /\.tsx?$/.test(entry.name))
        .map((entry) => entry.name),
      ...readdirSync(join(dashboardRoot, "widgets"), { withFileTypes: true })
        .filter((entry) => entry.isFile() && /\.tsx?$/.test(entry.name))
        .map((entry) => `widgets/${entry.name}`),
    ];
    const actualClientFiles = dashboardFiles.filter((file) =>
      readFileSync(join(dashboardRoot, file), "utf8").trimStart().startsWith('"use client"'),
    );

    expect(actualClientFiles.sort()).toEqual(clientFiles.sort());
  });
});

describe("incremental refresh failure display", () => {
  it("keeps READY detail access, shows data date and failure, and never offers a retry", () => {
    const list = membershipsFor();
    const failed = {
      ...membershipFor(0, "READY"),
      refresh_failure: {
        code: "INCREMENTAL_OVERLAP_CHANGED",
        requested_through: "2026-09-01",
        failed_at: "2026-09-01T08:00:00Z",
        overlap_failure_count: 2,
        first_conflict: {
          session_date: "2026-08-29",
          changed_fields: ["close", "volume"],
        },
      },
    } satisfies OwnerEquityV2MembershipListModel["memberships"][number];
    const viewModel = dashboardViewModel(
      null,
      { ...list, memberships: [failed] },
      {
        copy: stockBetaDictionary.ko,
        locale: "ko",
      },
    );
    const html = renderToStaticMarkup(<MembershipStatusWidget viewModel={viewModel} />);
    expect(html).toContain('data-lifecycle="READY"');
    expect(html).toContain("갱신 실패");
    expect(html).toContain("2026-09-01");
    expect(html).toContain("데이터 기준일");
    expect(html).toContain("2026-08-29");
    expect(html).toContain("마지막 승인 데이터를 표시하고 있습니다.");
    expect(html).toContain("기존 일봉과 새 응답의 값이 달라 갱신을 중단했습니다.");
    expect(html).toContain("현재 승인 세대의 겹침 충돌 실패 작업 수: 2");
    expect(html).toContain("첫 충돌 거래일: 2026-08-29");
    expect(html).toContain("close, volume");
    expect(html).toContain("INCREMENTAL_OVERLAP_CHANGED");
    expect(html).toContain(`/stock-beta/${failed.instrument_id}`);
    expect(html).not.toContain(stockBetaDictionary.ko.retry);

    const recovered = renderToStaticMarkup(
      <MembershipStatusWidget viewModel={{ ...viewModel, memberships: list.memberships }} />,
    );
    expect(recovered).not.toContain("갱신 실패");
    expect(recovered).not.toContain("INCREMENTAL_OVERLAP_CHANGED");
    expect(recovered).toContain("2026-08-29");

    const historical = renderToStaticMarkup(
      <MembershipStatusWidget
        viewModel={{
          ...viewModel,
          memberships: [
            {
              ...failed,
              refresh_failure: {
                code: "INCREMENTAL_OVERLAP_CHANGED",
                requested_through: "2026-09-01",
                failed_at: "2026-09-01T08:00:00Z",
                overlap_failure_count: 1,
              },
            },
          ],
        }}
      />,
    );
    expect(historical).toContain("현재 승인 세대의 겹침 충돌 실패 작업 수: 1");
    expect(historical).toContain("이 실패 기록에는 충돌 거래일과 변경 필드가 남아 있지 않습니다.");
  });

  it("accepts the optional contract but rejects incomplete or untyped refresh failures", () => {
    const membership = membershipFor(0, "READY");
    const schema = ownerEquityV2MembershipListSchema.shape.memberships.element;
    const refresh_failure = {
      code: "INCREMENTAL_OVERLAP_CHANGED",
      requested_through: "2026-09-01",
      failed_at: BASE_TIME,
      overlap_failure_count: 2,
      first_conflict: {
        session_date: "2026-08-29",
        changed_fields: ["close", "volume"],
      },
    };
    expect(schema.safeParse({ ...membership, refresh_failure }).success).toBe(true);
    expect(schema.safeParse(membership).success).toBe(true);
    expect(
      schema.safeParse({ ...membership, refresh_failure: { code: refresh_failure.code } }).success,
    ).toBe(false);
    expect(
      schema.safeParse({
        ...membership,
        refresh_failure: { ...refresh_failure, code: "broker free text" },
      }).success,
    ).toBe(false);
    expect(
      schema.safeParse({
        ...membership,
        refresh_failure: {
          ...refresh_failure,
          first_conflict: { ...refresh_failure.first_conflict, changed_fields: ["close", "close"] },
        },
      }).success,
    ).toBe(false);
    expect(
      schema.safeParse({
        ...membership,
        refresh_failure: {
          ...refresh_failure,
          code: "OTHER_FAILURE",
        },
      }).success,
    ).toBe(false);
  });

  it("classifies overlap-isolated READY memberships only when a snapshot is loaded and omits them", () => {
    const healthy = membershipFor(0, "READY");
    const conflicted = {
      ...membershipFor(1, "READY"),
      refresh_failure: {
        code: "INCREMENTAL_OVERLAP_CHANGED",
        requested_through: "2026-12-15",
        failed_at: "2026-12-16T06:00:00Z",
        overlap_failure_count: 2,
        first_conflict: {
          session_date: "2026-12-14",
          changed_fields: ["close", "volume"],
        },
      },
    } satisfies OwnerEquityV2MembershipListModel["memberships"][number];
    const otherFailure = {
      ...membershipFor(2, "READY"),
      refresh_failure: {
        code: "PROVIDER_UNAVAILABLE",
        requested_through: "2026-12-15",
        failed_at: "2026-12-16T06:00:00Z",
      },
    } satisfies OwnerEquityV2MembershipListModel["memberships"][number];
    const disabledConflicted = {
      ...membershipFor(3, "DISABLED"),
      refresh_failure: conflicted.refresh_failure,
    } satisfies OwnerEquityV2MembershipListModel["memberships"][number];

    const snapshotWithHealthyOnly = new Set([healthy.instrument_id]);
    const snapshotWithBoth = new Set([healthy.instrument_id, conflicted.instrument_id]);

    expect(isOverlapIsolatedMembership(conflicted, snapshotWithHealthyOnly)).toBe(true);
    expect(isOverlapIsolatedMembership(conflicted, snapshotWithBoth)).toBe(false);
    expect(isOverlapIsolatedMembership(conflicted, null)).toBe(false);
    expect(isOverlapIsolatedMembership(healthy, snapshotWithHealthyOnly)).toBe(false);
    expect(isOverlapIsolatedMembership(healthy, new Set())).toBe(false);
    expect(isOverlapIsolatedMembership(otherFailure, snapshotWithHealthyOnly)).toBe(false);
    expect(isOverlapIsolatedMembership(disabledConflicted, snapshotWithHealthyOnly)).toBe(false);
  });

  it.each(["en", "ko"] as const)(
    "hides the detail link and shows an isolated conflict notice for excluded READY memberships in %s while keeping healthy links",
    (locale) => {
      const t = stockBetaDictionary[locale];
      const healthy = {
        ...membershipFor(0, "READY"),
        instrument_id: "005380.KRX",
        coverage: {
          ...membershipFor(0, "READY").coverage,
          last_session: "2026-12-15",
        },
      } satisfies OwnerEquityV2MembershipListModel["memberships"][number];
      const isolated = {
        ...membershipFor(1, "READY"),
        instrument_id: "005930.KRX",
        coverage: {
          ...membershipFor(1, "READY").coverage,
          last_session: "2026-12-14",
        },
        refresh_failure: {
          code: "INCREMENTAL_OVERLAP_CHANGED",
          requested_through: "2026-12-15",
          failed_at: "2026-12-16T06:00:00Z",
          overlap_failure_count: 2,
          first_conflict: {
            session_date: "2026-12-14",
            changed_fields: ["close", "volume"],
          },
        },
      } satisfies OwnerEquityV2MembershipListModel["memberships"][number];
      const healthySignal = {
        ...signal(0),
        instrument_id: healthy.instrument_id,
      };
      const signalsWithHealthyOnly = ownerEquityV2LatestSignalsSchema.parse({
        snapshot: {
          as_of: "2026-12-15",
          published_at: BASE_TIME,
          row_count: 1,
          snapshot_id: uuidFromNumber(615),
          universe_sha256: SHA,
        },
        rows: [healthySignal],
        top5: [healthySignal],
      });
      const list: OwnerEquityV2MembershipListModel = {
        ...membershipsFor(["READY", "READY"]),
        memberships: [healthy, isolated],
      };

      const html = renderToStaticMarkup(
        <MembershipStatusWidget
          viewModel={dashboardViewModel(signalsWithHealthyOnly, list, {
            copy: t,
            locale,
          })}
        />,
      );

      expect(html).toContain(`/stock-beta/${healthy.instrument_id}`);
      expect(html).not.toContain(`/stock-beta/${isolated.instrument_id}`);
      expect(html).toContain('data-testid="stock-beta-overlap-isolated"');
      expect(html).toContain('data-tone="warning"');
      expect(html).toContain(t.overlapIsolatedLabel);
      expect(html).toContain(t.overlapIsolatedNotice);
      expect(html).toContain("2026-12-14");
      expect(html).toContain("2026-12-15");
      expect(html).toContain("close, volume");
      expect(html).toContain("INCREMENTAL_OVERLAP_CHANGED");
      expect(html.match(new RegExp(`>${t.disable}</button>`, "g")) ?? []).toHaveLength(2);

      const isolatedSignal = {
        ...signal(1),
        instrument_id: isolated.instrument_id,
      };
      const signalsWithBoth = ownerEquityV2LatestSignalsSchema.parse({
        snapshot: {
          as_of: "2026-12-15",
          published_at: BASE_TIME,
          row_count: 2,
          snapshot_id: uuidFromNumber(616),
          universe_sha256: SHA,
        },
        rows: [healthySignal, isolatedSignal],
        top5: [healthySignal, isolatedSignal],
      });
      const includedHtml = renderToStaticMarkup(
        <MembershipStatusWidget
          viewModel={dashboardViewModel(signalsWithBoth, list, {
            copy: t,
            locale,
          })}
        />,
      );
      expect(includedHtml).toContain(`/stock-beta/${isolated.instrument_id}`);
      expect(includedHtml).not.toContain('data-testid="stock-beta-overlap-isolated"');
      expect(includedHtml).toContain(t.refreshPreservedData);

      const unavailableHtml = renderToStaticMarkup(
        <MembershipStatusWidget
          viewModel={dashboardViewModel(null, list, {
            copy: t,
            locale,
          })}
        />,
      );
      expect(unavailableHtml).toContain(`/stock-beta/${isolated.instrument_id}`);
      expect(unavailableHtml).not.toContain('data-testid="stock-beta-overlap-isolated"');
    },
  );
});
