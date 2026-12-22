# ETF11 research panel

`panel.py` is the shared standard-library input layer for the factor and
portfolio studies. It returns a `Panel` with one `Row`
per ETF11 instrument and XKRX session. Prices are fixed four-decimal strings.
Each row carries raw open, high, low, and close prices. The synthetic high and
low are the maximum and minimum of its open and close.
The approved input uses raw scores from the Rust price-only factor engine.
The synthetic path computes the same three formulas in Python.

The synthetic mode checks the committed calendar against its manifest and
fixed SHA-256, then generates a deterministic price-return-only panel. It has
positive long-run drift, independently varying symbol returns, and enough
history for a 252-return fit. It is marked `SYNTHETIC` and carries no owner
artifact pins.

The owner-only mode uses the embedded approved v3 loader through
`crates/job-queue/examples/aq_panel.rs`. Build that example with the repository
Cargo workflow, then set `AQ_PANEL_BIN` to its absolute executable path and
`AQ_PANEL_SHA256` to its `sha256:<lowercase-hex>` digest. The loader checks both
values before starting the child. It sends bars and raw factor rows through a
dedicated inherited FIFO descriptor above 2. Standard output contains a
summary. Failures contain stable error codes only. Python keeps the raw
rows in memory and discards the pipe if the child or validation fails.

Run these offline checks from the repository root.

```sh
python3 scripts/research/etf11/check_panel.py
python3 scripts/research/etf11/panel.py --synthetic
```

For an approved artifact, build the helper in the shared Cargo slot with
`cargo build --locked --package job-queue --example aq_panel`. Pin the
absolute path to the resulting `debug/examples/aq_panel` and the digest of
that same build. The Linux owner path uses `/proc/self/fd` to access the pipe.
Use `--verify-prefix` to check the first complete signal date, the middle
session and the last session against independent truncated snapshots.

```sh
python3 scripts/research/etf11/panel.py --artifact-root "$APPROVED_ROOT" --verify-prefix
```

The command requires one explicit source. The Python API is
`load_panel(artifact_root: pathlib.Path | None)`: `None` explicitly requests
synthetic input, while a path explicitly requests the owner-only artifact.
There is no fallback between the two.

The research reports default to deterministic JSON. Add `--summary` to a
report command for a Korean table. Both formats use the same destination.
Synthetic reports go to stdout and take no segment or output path. Owner-only reports require `--segment exploration` or
`--segment evaluation` and a new output path outside the checkout. The helper
creates the file with mode 0600 inside an owner-owned mode-0700 directory and
refuses overwrite.

The owner-only output is retrospective `OWNER_ONLY`, `PRICE_RETURN_ONLY`
evidence with `vendor_snapshot=true` and `strict_pit=false`. It excludes cash
dividends. Historical ETF membership is not inferred, and a snapshot does not
prove that the information was available at the time. A null score is the
factor engine's `InsufficientLookback` outcome. Other input or calculation
errors reject the whole panel.

To run the owner study and standalone `lagrange-alpha` together, first choose
an existing private parent directory outside the checkout. The evaluation
lock path must stay fixed across output directories so a new output path cannot
reuse the held-out segment:

```sh
study_output="/var/lib/lagrange/data/research/etf11/evaluation-$(date -u +%Y%m%dT%H%M%SZ)"
bash scripts/ops/run-etf11-real-study.sh \
  --segment evaluation \
  --output-dir "$study_output" \
  --alpha-repo /data/research/lagrange-alpha \
  --evaluation-lock-file /var/lib/lagrange/data/research/etf11/.etf11-evaluation-consumed.lock
```

The bridge writes the panel as JSONL and Parquet files with mode `0600`, runs
`lagrange_alpha.evaluate` offline against the JSONL, and prints only its
sanitized status line, including whether the panel has full OHLC data. A failed
run removes partial outputs and releases a lock claimed by that run. The shared
evaluation lock is single-use unless the Owner explicitly approves
`--allow-repeat-evaluation`.

See [Python `uv.lock` Environment Policy](../../../docs/runbooks/python-environments.md)
for why `factor/` and `portfolio/` keep separate lockfiles from `nt/` and from
each other, plus their retirement triggers.
