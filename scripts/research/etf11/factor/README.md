# ETF11 factor report

AQ-04B measures whether the daily `momentum_12_1` ranking explains later ETF11
price-return rankings. It uses `panel.load_panel` and leaves
source loading and report-file security to `panel.py`.

From `scripts/research/etf11`, create the isolated Python 3.12 environment with
`uv sync --project factor --locked`. Then run the following offline commands.

```sh
uv run --project factor --locked --offline python -m factor.check_report
uv run --project factor --locked --offline python -m factor.report --synthetic
uv run --project factor --locked --offline python -m factor.report --synthetic --summary
```

JSON is the default. Use `--summary` for a Korean table. A private report
always goes to the requested new file, in either format.

The synthetic command loads only `panel.load_panel(None)` and writes JSON to
stdout. A real run requires both `--artifact-root` and `--segment` (`exploration`
or `evaluation`) plus `--output`. The shared panel writer accepts only a new
owner-private path outside the repository. This module never starts a real run
automatically. Follow the [panel setup](../README.md) before loading approved
data. Record the implementation, environment, hypothesis and configuration
hashes from exploration before evaluating once on the held-out period.

```sh
uv run --project factor --locked --offline python -m factor.report \
  --artifact-root "$APPROVED_ROOT" --segment exploration \
  --output "$OWNER_PRIVATE_DIR/factor-exploration.json"
```

## Method

The signal uses `momentum_12_1`. For each horizon `h` in 1, 5, and 20 XKRX
sessions, the return is `open[i+1+h] / open[i+1] - 1`. Each horizon has its own
forward table. The input XKRX session order skips holidays, and missing opens
remain missing. A pair whose signal and exit fall on opposite sides of the
2021/2022 split is counted and excluded.

Exploration signals start on 2017-08-01 and must exit by the 2021-12-30 open.
Evaluation signals start on 2022-01-03 and must exit by the final panel session.
The requested report contains only its selected segment. The synthetic report
contains both.

Daily Rank IC uses average ranks and Alphalens Reloaded. IC is Pearson correlation
on raw scores. Both report valid-day counts and reasons for undefined days.
Three-quantile returns preserve ties and omit a date if three groups cannot be
formed. Summaries include daily group means, pooled group means, group sizes,
high-minus-low returns, paired comparisons on dates valid for all horizons,
`return_12m` and `vol_60` Rank IC diagnostics, and regimes split by whether
`069500.KRX` had a positive prior 60-session adjusted-close return.

Rank IC uncertainty resamples consecutive calendar-month blocks with seed 42
and 2,000 repetitions. It reports 1-, 3-, and 6-month intervals. The evaluation
1-day interval uses the 3-month block as the primary estimate. The other
two block lengths show sensitivity. Reports mark price returns as
`PRICE_RETURN_ONLY` with `strict_pit=false`. Approved data carry `OWNER_ONLY` and
`vendor_snapshot=true`. Synthetic controls carry `SYNTHETIC` and `vendor_snapshot=false`.
They exclude cash distributions and describe retrospective ETF selection and the
limits of historical point-in-time knowledge.
