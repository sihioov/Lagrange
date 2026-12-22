import type { StockBetaDashboardWidgetViewModel } from "../dashboard/types";
import type { StockBetaDetailWidgetViewModel } from "../detail/types";
import type { StockBetaWidgetProps } from "../shared/widget-types";
import { StreamSelectedQuote } from "./intraday-stream-board";
import { intradayQuoteIdentityForMembership } from "./membership";

type CurrentQuoteWidgetViewModel =
  | StockBetaDashboardWidgetViewModel
  | StockBetaDetailWidgetViewModel;

function isDashboardViewModel(
  viewModel: CurrentQuoteWidgetViewModel,
): viewModel is StockBetaDashboardWidgetViewModel {
  return "signals" in viewModel;
}

export function CurrentQuoteWidget({
  viewModel,
}: StockBetaWidgetProps<CurrentQuoteWidgetViewModel>) {
  if (viewModel.marketStreamEnabled !== true) {
    return null;
  }
  const dashboard = isDashboardViewModel(viewModel);
  const selectedId = dashboard
    ? (viewModel.streamSelectedInstrumentId ?? viewModel.selectedInstrumentId ?? null)
    : viewModel.detail.signal.instrument_id;
  const selected = dashboard
    ? (viewModel.memberships.find(
        (membership) => membership.lifecycle === "READY" && membership.instrument_id === selectedId,
      ) ?? null)
    : (viewModel.intradayMembership ?? null);
  return (
    <StreamSelectedQuote
      identity={intradayQuoteIdentityForMembership(selected)}
      instrumentId={selectedId}
      locale={viewModel.locale}
    />
  );
}
