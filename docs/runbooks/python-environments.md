# Python `uv.lock` Environment Policy

Lagrange maintains exactly three locked Python environments. No fourth `pyproject.toml` or `uv.lock` may be added without an explicit architectural decision and an update to the guard in `scripts/ops/static-check.sh`.

## Approved environments

| Directory | Runtime scope | Python bound | Direct packages | Lockfile authority |
| --- | --- | --- | --- | --- |
| `nt/` | Production Docker images (`job-queue`, `backtest-runner`), host XKRX calendar refresh, CI `python-tests` | `>=3.12` | `exchange_calendars==4.13.2`, `nautilus_trader==1.231.0`, `pyarrow==25.0.0` (dev: `jsonschema`, `pyyaml`, `pytest`) | `nt/uv.lock` (frozen to new features per [ADR-0012](../decisions/0012-track-consolidation-and-operational-policies.md)) |
| `scripts/research/etf11/factor/` | Offline manual AQ-04B Alphalens rank-correlation study | `>=3.12,<3.13` | `alphalens-reloaded==0.5.1`, `numpy==2.5.1`, `pandas==3.0.5` | `scripts/research/etf11/factor/uv.lock` (self-hashed by `report.py` into `environment_sha256`) |
| `scripts/research/etf11/portfolio/` | Offline manual AQ-05B skfolio constrained-allocation study | `>=3.12,<3.13` | `skfolio==1.17.0`, `numpy==2.5.1`, `pandas==3.0.5`, `clarabel==0.11.1` | `scripts/research/etf11/portfolio/uv.lock` (`report.py` hashes `pyproject.toml` into `project_sha256` and `uv.lock` into `uv_lock_sha256`) |

## Why the three lockfiles stay separate

1. **Production vs. offline research isolation (`nt/` vs. `scripts/research/etf11/*`):** `nt/uv.lock` is baked into production images via `uv sync --project /opt/lagrange/nt --locked` and runs on the production host for daily XKRX calendar verification. Merging ~55 offline research packages (`matplotlib`, `ipython`, `plotly`, `scikit-learn`, `cvxpy-base`, `clarabel`, `skfolio`, `alphalens-reloaded`) into `nt/` would enlarge production images, widen CVE surface, invalidate CI caches, and violate the `nt/` freeze in [ADR-0012](../decisions/0012-track-consolidation-and-operational-policies.md).
2. **Independent study provenance (`factor/` vs. `portfolio/`):** Both studies hash their co-located `uv.lock` (`factor/report.py`, `portfolio/report.py`, verified by `portfolio/check_report.py`) for deterministic report reproducibility, and their transitive dependency trees are disjoint beyond the shared `numpy`/`pandas`/`scipy` numeric core and four small utility packages (44 vs. 20 packages).

## Retirement triggers

- **`nt/`:** Retire only after `exchange_calendars==4.13.2` host calendar refresh and the Rust runner spawns (`backtest-runner`, `recommendation/child.rs`) are explicitly decommissioned by an Owner decision.
- **`scripts/research/etf11/factor/` and `scripts/research/etf11/portfolio/`:** Re-evaluate independently after the Owner completes the approved v3 `exploration` (2018–2021) and `evaluation` runs under [ADR-0012](../decisions/0012-track-consolidation-and-operational-policies.md). Either study directory and its co-located lockfile can be retired independently without affecting production images or the other study.

## Automated guard

`scripts/ops/static-check.sh` enforces:

1. Exactly the three approved `pyproject.toml` and `uv.lock` pairs exist in the repository.
2. `nt/pyproject.toml` never declares offline research packages (`alphalens-reloaded`, `skfolio`, `clarabel`, `matplotlib`, `plotly`).
3. Both ETF11 research `pyproject.toml` files retain `requires-python = ">=3.12,<3.13"` matching `.python-version` (`3.12`).
