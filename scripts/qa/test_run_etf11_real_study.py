from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
RUNNER = ROOT / "scripts/ops/run-etf11-real-study.sh"
PRICE_SENTINELS = ("123456.78", "765432.10", "987654.32")
RETURN_SENTINELS = ("0.125", "0.25")
SENSITIVE_SENTINELS = PRICE_SENTINELS + RETURN_SENTINELS
REAL_ALPHA_REPO = Path("/data/research/lagrange-alpha")


class RealStudyBridgeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="etf11-real-study-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.research = self.repo / "scripts/research/etf11"
        self.alpha = self.root / "lagrange-alpha"
        self.artifacts = self.root / "approved-artifacts"
        self.output_parent = self.root / "first-output-parent"
        self.output_parent.mkdir()
        self.repo.mkdir()
        self.research.mkdir(parents=True)
        self.alpha.joinpath("src/lagrange_alpha").mkdir(parents=True)
        self.alpha.joinpath("pyproject.toml").write_text("[project]\nname='lagrange-alpha'\n")
        self.alpha.joinpath("src/lagrange_alpha/evaluate.py").write_text("# offline test double\n")
        self.artifacts.mkdir(mode=0o700)

        # Preserve the production runner byte-for-byte except for the cargo
        # output root: this test stubs Cargo and must keep all writes in /tmp.
        runner = RUNNER.read_text(encoding="utf-8")
        self.assertIn("CARGO_TARGET_DIR=/data/.cargo-target", runner)
        runner = runner.replace(
            "CARGO_TARGET_DIR=/data/.cargo-target",
            f"CARGO_TARGET_DIR={self.root / 'cargo-target'}",
            1,
        )
        self.runner = self.repo / "scripts/ops/run-etf11-real-study.sh"
        self.runner.parent.mkdir(parents=True)
        self.runner.write_text(runner, encoding="utf-8")
        self.runner.chmod(0o755)

        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()
        self.runtime = self.root / "runtime-locks"
        self.runtime.mkdir(mode=0o700)
        self.eval_args = self.root / "alpha-evaluate-args.txt"
        self._command(
            "git",
            "#!/bin/sh\n"
            "if [ \"$3\" = rev-parse ] && [ \"$4\" = --show-toplevel ]; then\n"
            "  printf '%s\\n' \"$TEST_REPO_ROOT\"\n"
            "elif [ \"$3\" = rev-parse ] && [ \"$4\" = HEAD ]; then\n"
            "  printf '%040d\\n' 224\n"
            "else exit 90; fi\n",
        )
        self._command(
            "awk",
            "#!/bin/sh\n"
            "case \"$*\" in\n"
            "  *MemAvailable:*) printf '5000000 3000000\\n' ;;\n"
            "  *) exec /usr/bin/awk \"$@\" ;;\n"
            "esac\n",
        )
        self.cargo_args = self.root / "cargo-args.txt"
        self._command(
            "cargo",
            "#!/bin/sh\n"
            "printf '%s\\n' \"$*\" >> \"$CARGO_ARGS_FILE\"\n"
            "example=\n"
            "manifest=\n"
            "while [ $# -gt 0 ]; do\n"
            "  if [ \"$1\" = --example ]; then shift; example=$1; fi\n"
            "  if [ \"$1\" = --manifest-path ]; then shift; manifest=$1; fi\n"
            "  shift\n"
            "done\n"
            "[ \"$manifest\" = \"$TEST_REPO_ROOT/Cargo.toml\" ] || exit 96\n"
            "mkdir -p \"$CARGO_TARGET_DIR/debug/examples\"\n"
            "printf '#!/bin/sh\\nexit 0\\n' > \"$CARGO_TARGET_DIR/debug/examples/$example\"\n"
            "chmod 0755 \"$CARGO_TARGET_DIR/debug/examples/$example\"\n",
        )
        self._command(
            "uv",
            "#!/bin/sh\n"
            "if [ -n \"$UV_BLOCK_ALPHA_REPO\" ]; then\n"
            "  case \"$*\" in\n"
            "    *\"$UV_BLOCK_ALPHA_REPO\"*) : > \"$UV_ALPHA_INVOKED\"; exit 97 ;;\n"
            "  esac\n"
            "fi\n"
            "case \"$*\" in\n"
            "  *read_ndjson*)\n"
            "    output=\n"
            "    for argument in \"$@\"; do output=$argument; done\n"
            "    [ -n \"$output\" ] || exit 93\n"
            "    (umask 077; set -C; printf 'PARQUET_FIXTURE' > \"$output\")\n"
            "    ;;\n"
            "  *-m\\ lagrange_alpha.evaluate*)\n"
            "    output= lock=\n"
            "    previous=\n"
            "    for argument in \"$@\"; do\n"
            "      if [ \"$previous\" = --output ]; then output=$argument; fi\n"
            "      if [ \"$previous\" = --evaluation-lock-file ]; then lock=$argument; fi\n"
            "      previous=$argument\n"
            "    done\n"
            "    [ -n \"$output\" ] && [ -n \"$lock\" ] && [ -f \"$lock\" ] || exit 91\n"
            "    printf '%s\\n' \"$@\" > \"$UV_EVALUATE_ARGS_FILE\"\n"
            "    if [ \"${ALPHA_EVALUATE_FAIL:-0}\" = 1 ]; then\n"
            "      printf '{\\\"partial\\\":true}\\n' > \"$output\"\n"
            f"      printf 'price={PRICE_SENTINELS[0]} {PRICE_SENTINELS[1]} {PRICE_SENTINELS[2]} return={RETURN_SENTINELS[0]} {RETURN_SENTINELS[1]}\\n' >&2\n"
            "      exit 42\n"
            "    fi\n"
            "    cat > \"$output\" <<'JSON'\n"
            "{\"ohlc_fidelity\":\"full_ohlc\",\"runtime\":{\"performance_gate_passed\":true},\"promotion_gates\":{\"relative_momentum\":{\"promoted\":true}}}\n"
            "JSON\n"
            "    ;;\n"
            "  *-m\\ factor.report*|*-m\\ portfolio.report*)\n"
            "    output= previous=\n"
            "    for argument in \"$@\"; do\n"
            "      if [ \"$previous\" = --output ]; then output=$argument; fi\n"
            "      previous=$argument\n"
            "    done\n"
            "    [ -n \"$output\" ] || exit 92\n"
            "    printf '{ }\\n' > \"$output\"\n"
            "    ;;\n"
            "  *) ;;\n"
            "esac\n",
        )

        self.research.joinpath("check_panel.py").write_text("raise SystemExit(0)\n")
        self.research.joinpath("panel.py").write_text(
            "from dataclasses import dataclass\n"
            "from pathlib import Path\n"
            "import sys\n"
            "@dataclass\n"
            "class Row:\n"
            "    session_date: str = '2026-01-02'\n"
            "    instrument_id: str = '069500.KRX'\n"
            f"    raw_open: str = '{PRICE_SENTINELS[0]}'\n"
            f"    raw_high: str = '{PRICE_SENTINELS[2]}'\n"
            "    raw_low: str = '111111.11'\n"
            f"    raw_close: str = '{PRICE_SENTINELS[1]}'\n"
            "    raw_volume: int = 1234567\n"
            f"    adjusted_close: str = '{PRICE_SENTINELS[2]}'\n"
            "    momentum_12_1: float = 0.125\n"
            "    return_12m: float = 0.25\n"
            "    vol_60: float = 0.5\n"
            "class Panel:\n"
            "    rows = (Row(),)\n"
            "def load_panel(artifact_root):\n"
            "    assert isinstance(artifact_root, Path)\n"
            "    return Panel()\n"
            "if __name__ == '__main__':\n"
            "    raise SystemExit(0)\n"
        )
        portfolio = self.research / "portfolio"
        portfolio.mkdir()
        portfolio.joinpath("__init__.py").write_text("")
        portfolio.joinpath("check_baseline.py").write_text("raise SystemExit(0)\n")
        portfolio.joinpath("baseline.py").write_text(
            "import sys\n"
            "from pathlib import Path\n"
            "args = sys.argv[1:]\n"
            "output = Path(args[args.index('--output') + 1])\n"
            "output.write_text('{}\\n', encoding='utf-8')\n"
        )
        (self.research / "factor").mkdir()
        (self.research / "factor/pyproject.toml").write_text("[project]\nname='factor'\n")
        (self.research / "portfolio/pyproject.toml").write_text("[project]\nname='portfolio'\n")

    def _command(self, name: str, body: str) -> None:
        path = self.bin_dir / name
        path.write_text(body, encoding="utf-8")
        path.chmod(0o755)

    def _run(
        self,
        output: Path,
        lock: Path | None,
        *extra: str,
        segment: str = "evaluation",
        alpha: Path | None = None,
        block_alpha_uv: bool = False,
        fail_evaluate: bool = False,
    ) -> subprocess.CompletedProcess[str]:
        environment = os.environ.copy()
        environment.update(
            {
                "PATH": f"{self.bin_dir}:{environment['PATH']}",
                "TEST_REPO_ROOT": str(self.repo),
                "CARGO_ARGS_FILE": str(self.cargo_args),
                "UV_EVALUATE_ARGS_FILE": str(self.eval_args),
                "ALPHA_VENV_INVOCATIONS": str(self.root / "alpha-venv-invocations.txt"),
                "LAGRANGE_HEAVY_LOCK_DIR": str(self.runtime),
                "TMPDIR": str(self.root),
            }
        )
        if block_alpha_uv:
            environment.update(
                {
                    "UV_BLOCK_ALPHA_REPO": str(alpha or self.alpha),
                    "UV_ALPHA_INVOKED": str(self.root / "alpha-uv-invoked"),
                }
            )
        if fail_evaluate:
            environment["ALPHA_EVALUATE_FAIL"] = "1"
        arguments = [
            str(self.runner),
            "--segment",
            segment,
            "--artifact-root",
            str(self.artifacts),
            "--output-dir",
            str(output),
            "--alpha-repo",
            str(alpha or self.alpha),
        ]
        if lock is not None:
            arguments.extend(["--evaluation-lock-file", str(lock)])
        arguments.extend(extra)
        return subprocess.run(
            arguments,
            text=True,
            capture_output=True,
            env=environment,
            check=False,
        )

    def test_alpha_repo_preflight_requires_the_evaluator_contract(self) -> None:
        invalid_alpha = self.root / "incomplete-alpha"
        invalid_alpha.mkdir()
        result = self._run(
            self.output_parent / "preflight",
            self.root / "preflight.lock",
            "--preflight-only",
            alpha=invalid_alpha,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("pyproject.toml and src/lagrange_alpha/evaluate.py", result.stderr)
        self.assertNotIn(PRICE_SENTINELS[0], result.stdout + result.stderr)

    def test_full_offline_bridge_is_private_sanitized_and_shares_the_lock(self) -> None:
        output = self.output_parent / "study"
        lock = self.root / "shared-evaluation.lock"
        result = self._run(output, lock)
        self.assertEqual(result.returncode, 0, result.stderr)

        panel = output / "etf11-panel-evaluation.jsonl"
        panel_parquet = output / "etf11-panel-evaluation.parquet"
        report = output / "lagrange-alpha-evaluation.json"
        self.assertEqual(panel.stat().st_mode & 0o777, 0o600)
        self.assertEqual(panel_parquet.stat().st_mode & 0o777, 0o600)
        self.assertTrue(report.is_file())
        panel_bytes = panel.read_bytes()
        self.assertTrue(all(value.encode() in panel_bytes for value in SENSITIVE_SENTINELS))
        self.assertIn(b'"raw_high":"987654.32"', panel_bytes)
        self.assertIn(b'"raw_low":"111111.11"', panel_bytes)
        self.assertTrue(report.read_text(encoding="utf-8").startswith("{"))
        self.assertEqual(panel_parquet.read_bytes(), b"PARQUET_FIXTURE")
        self.assertTrue(lock.is_file())
        self.assertEqual(lock.stat().st_mode & 0o777, 0o600)

        cargo_lines = self.cargo_args.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(cargo_lines), 2)
        self.assertTrue(
            all(f"--manifest-path {self.repo / 'Cargo.toml'}" in line for line in cargo_lines),
            cargo_lines,
        )
        self.assertTrue(any("--example aq_panel" in line for line in cargo_lines), cargo_lines)
        self.assertTrue(any("--example aq_replay" in line for line in cargo_lines), cargo_lines)

        alpha_args = self.eval_args.read_text(encoding="utf-8").splitlines()
        self.assertIn("--locked", alpha_args)
        self.assertIn("--offline", alpha_args)
        self.assertIn("--jsonl", alpha_args)
        self.assertEqual(alpha_args[alpha_args.index("--jsonl") + 1], str(panel))
        self.assertIn("--segment", alpha_args)
        self.assertEqual(alpha_args[alpha_args.index("--segment") + 1], "evaluation")
        self.assertIn("--evaluation-lock-file", alpha_args)
        self.assertEqual(alpha_args[alpha_args.index("--evaluation-lock-file") + 1], str(lock))
        self.assertIn("--allow-repeat-evaluation", alpha_args)
        self.assertIn("lagrange_alpha.uv_sync exit=0", result.stdout)
        self.assertIn("lagrange_alpha.import_check exit=0", result.stdout)
        self.assertIn(
            "lagrange_alpha.evaluate exit=0 performance_gate_passed=true promoted_candidates=relative_momentum ohlc_fidelity=full_ohlc",
            result.stdout,
        )
        output_text = result.stdout + result.stderr
        self.assertTrue(all(value not in output_text for value in SENSITIVE_SENTINELS))
        self.assertRegex(output_text, r"(?m)^lagrange_alpha\.evaluate exit=0 performance_gate_passed=true promoted_candidates=relative_momentum ohlc_fidelity=full_ohlc$")

        second_output_parent = self.root / "different-output-parent"
        second_output_parent.mkdir()
        second = self._run(second_output_parent / "study", lock)
        self.assertNotEqual(second.returncode, 0)
        self.assertIn("held-out evaluation was already consumed", second.stderr)
        self.assertNotIn(PRICE_SENTINELS[0], second.stdout + second.stderr)
        self.assertFalse((second_output_parent / "study").exists())

    def test_consumed_lock_rejection_does_not_create_output_directory(self) -> None:
        output = self.output_parent / "consumed-study"
        lock_parent = self.root / "lock-parent"
        lock_parent.mkdir()
        lock = lock_parent / "evaluation.lock"
        lock.write_text("already consumed\n", encoding="utf-8")

        result = self._run(output, lock)

        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(output.exists())
        self.assertIn(str(lock_parent), result.stderr)
        self.assertNotIn(str(self.output_parent), result.stderr)

    def test_failed_evaluation_scrubs_diagnostics_and_rolls_back_new_lock(self) -> None:
        output = self.output_parent / "failed-study"
        lock = self.root / "failed-lock-parent" / "evaluation.lock"
        lock.parent.mkdir()

        failed = self._run(output, lock, fail_evaluate=True)

        self.assertNotEqual(failed.returncode, 0)
        combined = failed.stdout + failed.stderr
        self.assertRegex(failed.stderr, r"(?m)^lagrange_alpha\.evaluate failed: .+$")
        self.assertTrue(all(value not in combined for value in SENSITIVE_SENTINELS))
        self.assertFalse(output.exists())
        self.assertFalse(lock.exists())

        healthy = self._run(output, lock)
        self.assertEqual(healthy.returncode, 0, healthy.stdout + healthy.stderr)
        self.assertTrue((output / "lagrange-alpha-evaluation.json").is_file())
        self.assertTrue(lock.is_file())

    def test_failed_repeat_evaluation_preserves_existing_lock(self) -> None:
        first_output = self.output_parent / "first-consumed-study"
        lock = self.root / "repeat-lock-parent" / "evaluation.lock"
        lock.parent.mkdir()
        first = self._run(first_output, lock)
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)

        failed_output = self.output_parent / "failed-repeat-study"
        failed = self._run(failed_output, lock, "--allow-repeat-evaluation", fail_evaluate=True)

        self.assertNotEqual(failed.returncode, 0)
        self.assertTrue(lock.is_file())
        self.assertEqual(lock.stat().st_mode & 0o777, 0o600)
        self.assertFalse(failed_output.exists())

    def test_preprovisioned_venv_runs_all_alpha_steps_without_alpha_uv(self) -> None:
        venv_bin = self.alpha / ".venv/bin"
        venv_bin.mkdir(parents=True)
        invocations = self.root / "alpha-venv-invocations.txt"
        python = venv_bin / "python"
        python.write_text(
            "#!/bin/sh\n"
            "printf '%s\\n' \"$*\" >> \"$ALPHA_VENV_INVOCATIONS\"\n"
            "if [ \"$1\" = -c ]; then\n"
            "  case \"$2\" in\n"
            "    *'import lagrange_alpha.evaluate, polars, numpy'*) exit 0 ;;\n"
            "    *'pl.read_ndjson'*) (umask 077; set -C; printf 'PARQUET_FIXTURE' > \"$4\"); exit $? ;;\n"
            "    *) exit 94 ;;\n"
            "  esac\n"
            "fi\n"
            "if [ \"$1\" = -m ] && [ \"$2\" = lagrange_alpha.evaluate ]; then\n"
            "  output= lock= previous=\n"
            "  for argument in \"$@\"; do\n"
            "    if [ \"$previous\" = --output ]; then output=$argument; fi\n"
            "    if [ \"$previous\" = --evaluation-lock-file ]; then lock=$argument; fi\n"
            "    previous=$argument\n"
            "  done\n"
            "  [ -n \"$output\" ] && [ -f \"$lock\" ] || exit 91\n"
            "  cat > \"$output\" <<'JSON'\n"
            "{\"runtime\":{\"performance_gate_passed\":true},\"promotion_gates\":{}}\n"
            "JSON\n"
            "  exit 0\n"
            "fi\n"
            "exit 95\n",
            encoding="utf-8",
        )
        python.chmod(0o755)

        output = self.output_parent / "preprovisioned-study"
        result = self._run(
            output,
            self.root / "preprovisioned.lock",
            alpha=self.alpha,
            block_alpha_uv=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("lagrange_alpha.python=preprovisioned_venv", result.stdout)
        self.assertIn("lagrange_alpha.import_check exit=0", result.stdout)
        self.assertIn("etf11-panel.parquet.export exit=0", result.stdout)
        self.assertIn("lagrange_alpha.evaluate exit=0", result.stdout)
        self.assertFalse((self.root / "alpha-uv-invoked").exists())
        calls = invocations.read_text(encoding="utf-8")
        self.assertIn("import lagrange_alpha.evaluate, polars, numpy", calls)
        self.assertIn("pl.read_ndjson(source_path, infer_schema_length=None)", calls)
        self.assertIn("-m lagrange_alpha.evaluate", calls)
        self.assertTrue((output / "etf11-panel-evaluation.parquet").is_file())
        self.assertTrue((output / "lagrange-alpha-evaluation.json").is_file())

    def test_real_alpha_checkout_full_synthetic_panel_exports_parquet_and_evaluates(self) -> None:
        if not REAL_ALPHA_REPO.is_dir():
            self.skipTest("/data/research/lagrange-alpha is absent on this runner")
        python = REAL_ALPHA_REPO / ".venv/bin/python"
        if not python.is_file() or not os.access(python, os.X_OK):
            self.skipTest("real lagrange-alpha checkout has no executable .venv/bin/python")

        real_panel_path = ROOT / "scripts/research/etf11/panel.py"
        self.research.joinpath("panel.py").write_text(
            "import importlib.util\n"
            "from pathlib import Path\n"
            "import sys\n"
            f"_REAL_PANEL = Path({str(real_panel_path)!r})\n"
            "def load_panel(artifact_root):\n"
            "    assert isinstance(artifact_root, Path)\n"
            "    spec = importlib.util.spec_from_file_location('_real_etf11_panel', _REAL_PANEL)\n"
            "    assert spec is not None and spec.loader is not None\n"
            "    module = importlib.util.module_from_spec(spec)\n"
            "    sys.modules[spec.name] = module\n"
            "    spec.loader.exec_module(module)\n"
            "    return module.load_panel(None)\n"
            "if __name__ == '__main__':\n"
            "    raise SystemExit(0)\n",
            encoding="utf-8",
        )

        output = self.output_parent / "real-alpha-synthetic-exploration"
        result = self._run(
            output,
            None,
            segment="exploration",
            alpha=REAL_ALPHA_REPO,
            block_alpha_uv=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("lagrange_alpha.python=preprovisioned_venv", result.stdout)
        self.assertIn("etf11-panel.export exit=0", result.stdout)
        self.assertIn("etf11-panel.parquet.export exit=0", result.stdout)
        self.assertRegex(
            result.stdout,
            r"(?m)^lagrange_alpha\.evaluate exit=0 performance_gate_passed=true promoted_candidates=[A-Za-z0-9_,.-]+ ohlc_fidelity=full_ohlc$",
        )
        self.assertFalse((self.root / "alpha-uv-invoked").exists())

        panel_jsonl = output / "etf11-panel-exploration.jsonl"
        panel_parquet = output / "etf11-panel-exploration.parquet"
        report_path = output / "lagrange-alpha-exploration.json"
        self.assertEqual(panel_jsonl.stat().st_mode & 0o777, 0o600)
        self.assertEqual(panel_parquet.stat().st_mode & 0o777, 0o600)
        self.assertTrue(report_path.is_file())

        report = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertEqual(report.get("source"), "OWNER_JSONL")
        self.assertEqual(report.get("ohlc_fidelity"), "full_ohlc")
        self.assertEqual(report.get("runtime", {}).get("ohlc_fidelity"), "full_ohlc")
        self.assertIs(report.get("runtime", {}).get("performance_gate_passed"), True)

        inspect = subprocess.run(
            [
                str(python),
                "-c",
                "import json, sys, polars as pl; "
                "df = pl.read_parquet(sys.argv[1]); "
                "print(json.dumps({'height': df.height, 'columns': df.columns, "
                "'momentum_dtype': str(df.schema['momentum_12_1']), "
                "'momentum_nulls': int(df['momentum_12_1'].null_count())}))",
                str(panel_parquet),
            ],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(inspect.returncode, 0, inspect.stdout + inspect.stderr)
        meta = json.loads(inspect.stdout)
        self.assertEqual(meta["height"], 26972)
        self.assertIn("raw_high", meta["columns"])
        self.assertIn("raw_low", meta["columns"])
        self.assertEqual(meta["momentum_dtype"], "Float64")
        self.assertEqual(meta["momentum_nulls"], 2508)

    def test_real_alpha_checkout_preflight_uses_its_provisioned_venv(self) -> None:
        if not REAL_ALPHA_REPO.is_dir():
            self.skipTest("/data/research/lagrange-alpha is absent on this runner")
        python = REAL_ALPHA_REPO / ".venv/bin/python"
        if not python.is_file() or not os.access(python, os.X_OK):
            self.skipTest("real lagrange-alpha checkout has no executable .venv/bin/python")

        with tempfile.TemporaryDirectory(prefix="etf11-real-alpha-preflight-") as directory:
            root = Path(directory)
            artifacts = root / "readable-artifacts"
            output = root / "private-output"
            artifacts.mkdir(mode=0o755)
            output.mkdir(mode=0o700)
            output.chmod(0o700)
            result = subprocess.run(
                [
                    str(RUNNER),
                    "--preflight-only",
                    "--segment",
                    "exploration",
                    "--artifact-root",
                    str(artifacts),
                    "--output-dir",
                    str(output),
                    "--alpha-repo",
                    str(REAL_ALPHA_REPO),
                ],
                text=True,
                capture_output=True,
                check=False,
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("lagrange_alpha.python=preprovisioned_venv", result.stdout)
        self.assertIn("lagrange_alpha.import_check exit=0", result.stdout)

    def test_relative_duplicate_and_repository_local_lock_paths_are_rejected(self) -> None:
        base = [
            str(self.runner),
            "--segment",
            "evaluation",
            "--artifact-root",
            str(self.artifacts),
            "--output-dir",
            str(self.output_parent / "paths"),
        ]
        env = os.environ.copy()
        env.update({"PATH": f"{self.bin_dir}:{env['PATH']}", "TEST_REPO_ROOT": str(self.repo)})
        cases = (
            base + ["--evaluation-lock-file", "relative.lock"],
            base + ["--evaluation-lock-file", str(self.root / "one"), "--evaluation-lock-file", str(self.root / "two")],
            base + ["--evaluation-lock-file", str(self.repo / "inside.lock")],
        )
        for arguments in cases:
            with self.subTest(arguments=arguments[-2:]):
                result = subprocess.run(arguments, text=True, capture_output=True, env=env, check=False)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn(PRICE_SENTINELS[0], result.stdout + result.stderr)

    def test_alpha_repo_rejects_relative_and_duplicate_paths(self) -> None:
        base = [
            str(self.runner),
            "--segment",
            "evaluation",
            "--artifact-root",
            str(self.artifacts),
            "--output-dir",
            str(self.output_parent / "alpha-paths"),
        ]
        env = os.environ.copy()
        env.update({"PATH": f"{self.bin_dir}:{env['PATH']}", "TEST_REPO_ROOT": str(self.repo)})
        cases = (
            base + ["--alpha-repo", "relative/lagrange-alpha"],
            base + ["--alpha-repo", str(self.alpha), "--alpha-repo", str(self.alpha)],
        )
        for arguments in cases:
            with self.subTest(arguments=arguments[-2:]):
                result = subprocess.run(arguments, text=True, capture_output=True, env=env, check=False)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn(PRICE_SENTINELS[0], result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
