#!/usr/bin/env python3

from __future__ import annotations

import hashlib
import io
import json
import os
import stat
import tempfile
import unittest
from dataclasses import asdict, replace
from decimal import Decimal
from pathlib import Path
from statistics import correlation
from types import SimpleNamespace
from unittest.mock import patch

import panel


class PanelChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.panel = panel.load_panel(None)

    def test_calendar_matches_manifest_and_expected_hash(self) -> None:
        sessions, digest = panel._read_calendar()
        self.assertEqual(panel.SESSION_COUNT, len(sessions))
        self.assertEqual(panel.CALENDAR_SHA256, digest)
        self.assertEqual(panel.CALENDAR_START, sessions[0])
        self.assertEqual(panel.CALENDAR_END, sessions[-1])

    def test_synthetic_panel_has_complete_fixed_basis(self) -> None:
        value = self.panel
        panel._validate_panel(value, panel._read_calendar()[0])
        self.assertEqual("SYNTHETIC", value.source)
        self.assertEqual(panel.ROW_COUNT, len(value.rows))
        self.assertEqual(
            (panel.CALENDAR_START, panel.INSTRUMENTS[0]),
            (value.rows[0].session_date, value.rows[0].instrument_id),
        )
        self.assertEqual(
            (panel.CALENDAR_END, panel.INSTRUMENTS[-1]),
            (value.rows[-1].session_date, value.rows[-1].instrument_id),
        )
        self.assertEqual(value.rows, panel.load_panel(None).rows)
        self.assertEqual({"synthetic_contract": "aq04a-v1"}, value.pins)
        self.assertTrue(all(row.raw_close == row.adjusted_close for row in value.rows))
        self.assertTrue(all(row.raw_high and row.raw_low for row in value.rows))
        self.assertTrue(
            all(
                Decimal(row.raw_low)
                <= min(Decimal(row.raw_open), Decimal(row.raw_close))
                <= max(Decimal(row.raw_open), Decimal(row.raw_close))
                <= Decimal(row.raw_high)
                for row in value.rows
            )
        )
        self.assertTrue(all(len(row.raw_close.rsplit(".", 1)[1]) == 4 for row in value.rows))
        self.assertTrue(all(row.momentum_12_1 is None for row in value.rows[: len(panel.INSTRUMENTS)]))
        factors = ("momentum_12_1", "return_12m", "vol_60")
        self.assertTrue(all(getattr(value.rows[-1], factor) is not None for factor in factors))

    def test_synthetic_returns_have_drift_and_252_day_variation(self) -> None:
        by_symbol = {
            instrument: [row for row in self.panel.rows if row.instrument_id == instrument]
            for instrument in panel.INSTRUMENTS
        }
        for rows in by_symbol.values():
            self.assertGreater(Decimal(rows[-1].adjusted_close), Decimal(rows[0].adjusted_close))

        return_series = {}
        for instrument, rows in by_symbol.items():
            closes = [Decimal(row.adjusted_close) for row in rows[-253:]]
            returns = [float(closes[index] / closes[index - 1] - 1) for index in range(1, len(closes))]
            self.assertEqual(252, len(returns))
            self.assertGreater(max(returns) - min(returns), 0.001)
            return_series[instrument] = returns
        for left_index, left in enumerate(panel.INSTRUMENTS):
            for right in panel.INSTRUMENTS[left_index + 1 :]:
                self.assertLess(abs(correlation(return_series[left], return_series[right])), 0.9)

        ties = 0
        for index in range(1, panel.SESSION_COUNT):
            daily = []
            for rows in by_symbol.values():
                previous = Decimal(rows[index - 1].adjusted_close)
                current = Decimal(rows[index].adjusted_close)
                daily.append(current / previous)
            ties += len(set(daily)) != len(panel.INSTRUMENTS)
        self.assertGreater(panel.SESSION_COUNT - 1 - ties, int((panel.SESSION_COUNT - 1) * 0.9))

    def test_calendar_and_month_end_use_the_last_available_session(self) -> None:
        by_date = {r.session_date: r for r in self.panel.rows if r.instrument_id == "069500.KRX"}
        self.assertNotIn("2022-01-31", by_date)
        self.assertNotIn("2022-02-01", by_date)
        previous_month = float(by_date["2022-01-28"].adjusted_close)
        previous_year = float(by_date["2021-02-26"].adjusted_close)
        for day in ("2022-02-03", "2022-02-28"):
            self.assertAlmostEqual(by_date[day].momentum_12_1, previous_month / previous_year - 1)

    def test_duplicate_key_and_nonpositive_prices_are_rejected(self) -> None:
        sessions, _ = panel._read_calendar()
        first, *rest = self.panel.rows
        for bad in (rest[0], replace(first, raw_open="0.0000"), replace(first, raw_close="-1.0000")):
            with self.subTest(bad=bad), self.assertRaises(panel.PanelError):
                panel._validate_panel(replace(self.panel, rows=(bad, *rest)), sessions)

    def test_ohlc_prices_must_contain_open_and_close(self) -> None:
        sessions, _ = panel._read_calendar()
        first, *rest = self.panel.rows
        invalid_rows = (
            replace(first, raw_high="1.0000"),
            replace(first, raw_low=f"{Decimal(first.raw_close) + Decimal('1.0000'):.4f}"),
        )
        for bad in invalid_rows:
            with self.subTest(bad=bad), self.assertRaises(panel.PanelError):
                panel._validate_panel(replace(self.panel, rows=(bad, *rest)), sessions)

    def test_validation_rejects_missing_rows_and_basis_mismatch(self) -> None:
        sessions = panel._read_calendar()[0]
        with self.assertRaises(panel.PanelError):
            panel._validate_panel(replace(self.panel, rows=self.panel.rows[:-1]), sessions)
        first = replace(self.panel.rows[0], adjusted_close="100.0001")
        with self.assertRaises(panel.PanelError):
            panel._validate_panel(replace(self.panel, rows=(first, *self.panel.rows[1:])), sessions)
        bad_scale = replace(self.panel.rows[0], raw_open="100.000")
        with self.assertRaises(panel.PanelError):
            panel._validate_panel(replace(self.panel, rows=(bad_scale, *self.panel.rows[1:])), sessions)

    def test_verified_binary_requires_exact_name_path_and_hash(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / "aq-helper"
            binary.write_bytes(b"verified helper")
            binary.chmod(0o700)
            digest = hashlib.sha256(binary.read_bytes()).hexdigest()
            with patch.dict(
                os.environ,
                {"AQ_PANEL_BIN": str(binary), "AQ_PANEL_SHA256": f"sha256:{digest}"},
                clear=True,
            ):
                self.assertEqual(binary, panel.verified_binary("aq_panel"))
                with self.assertRaises(panel.PanelError):
                    panel.verified_binary("aq_replay")
                with self.assertRaises(panel.PanelError):
                    panel.verified_binary("other")
            with patch.dict(
                os.environ,
                {"AQ_REPLAY_BIN": str(binary), "AQ_REPLAY_SHA256": digest},
                clear=True,
            ):
                self.assertEqual(binary, panel.verified_binary("aq_replay"))
            with patch.dict(
                os.environ,
                {"AQ_PANEL_BIN": str(binary), "AQ_PANEL_SHA256": "0" * 64},
                clear=True,
            ):
                with self.assertRaises(panel.PanelError):
                    panel.verified_binary("aq_panel")

    def test_owner_panel_decodes_only_the_private_child_pipe(self) -> None:
        header = {
            "record": "metadata",
            "source": "OWNER_ONLY",
            "pins": panel._expected_pins(),
            "prefix_verified": False,
        }
        lines = [json.dumps(header, separators=(",", ":"))]
        lines.extend(json.dumps(asdict(row), separators=(",", ":")) for row in self.panel.rows)
        data = ("\n".join(lines) + "\n").encode()
        stdout = b"aq_panel source=OWNER_ONLY sessions=2452 instruments=11 rows=26972 prefix_verified=false\n"

        def drain(_process: object, read_fd: int) -> tuple[bytes, bytes, bytes, int]:
            os.close(read_fd)
            return data, stdout, b"", 0

        with (
            patch.dict(
                os.environ,
                {"AQ_PANEL_BIN": "/tmp/aq-panel", "AQ_PANEL_SHA256": "0" * 64},
            ),
            patch("panel.verified_binary", return_value=Path("/tmp/aq-panel")),
            patch("panel.subprocess.Popen", return_value=SimpleNamespace(returncode=0)),
            patch("panel._read_child_pipe", side_effect=drain),
        ):
            value = panel.load_panel(Path("/owner/approved"))
        self.assertEqual("OWNER_ONLY", value.source)
        self.assertEqual(panel.ROW_COUNT, len(value.rows))
        self.assertEqual(panel._expected_pins(), value.pins)
        self.assertIn("raw_high", asdict(value.rows[0]))
        self.assertIn("raw_low", asdict(value.rows[0]))

        header["pins"]["candidate_content_sha256"] = "sha256:" + "0" * 64
        bad_lines = [json.dumps(header, separators=(",", ":")), *lines[1:]]
        with self.assertRaises(panel.PanelError):
            panel._decode_child_output(("\n".join(bad_lines) + "\n").encode())

        header["pins"] = panel._expected_pins()
        missing_high = asdict(self.panel.rows[0])
        missing_high.pop("raw_high")
        with self.assertRaises(panel.PanelError):
            panel._decode_child_output(
                (json.dumps(header, separators=(",", ":")) + "\n"
                 + json.dumps(missing_high, separators=(",", ":")) + "\n").encode()
            )

    def test_report_args_requires_an_explicit_valid_source(self) -> None:
        self.assertTrue(panel.report_args(["--synthetic"]).synthetic)
        self.assertIsNone(panel.report_args(["--synthetic"]).artifact_root)
        for argv in ([], ["--synthetic", "--output", "/tmp/result.json"], ["--artifact-root", "/private"]):
            with self.subTest(argv=argv), patch("sys.stderr", io.StringIO()):
                with self.assertRaises(SystemExit):
                    panel.report_args(argv)
        args = panel.report_args(
            ["--artifact-root", "/private/artifact", "--segment", "exploration", "--output", "/private/report.json"]
        )
        self.assertEqual(Path("/private/artifact"), args.artifact_root)
        self.assertEqual("exploration", args.segment)

    def test_panel_cli_requires_exactly_one_source(self) -> None:
        for argv in ([], ["--synthetic", "--artifact-root", "/private/artifact"]):
            with self.subTest(argv=argv), patch("sys.stderr", io.StringIO()):
                with self.assertRaises(SystemExit):
                    panel._panel_args(argv)

    def test_summary_is_opt_in_and_honors_the_private_destination(self) -> None:
        def summary(data):
            return f"합성 검증 {data['rows']}행"

        args = panel.report_args(["--synthetic"])
        self.assertFalse(args.summary)
        stdout = io.StringIO()
        with patch("sys.stdout", stdout):
            panel.write_report(args, {"rows": 11}, render_summary=summary)
            args = panel.report_args(["--synthetic", "--summary"])
            panel.write_report(args, {"rows": 11}, render_summary=summary)
        self.assertEqual(stdout.getvalue(), '{"rows":11}\n합성 검증 11행\n')
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "report.txt"
            args = panel.report_args([
                "--artifact-root", folder, "--segment", "exploration",
                "--output", str(output), "--summary",
            ])
            stdout = io.StringIO()
            with patch("sys.stdout", stdout):
                panel.write_report(args, {"rows": 11}, render_summary=summary)
                with self.assertRaises(panel.PanelError):
                    panel.write_report(args, {"rows": 12}, render_summary=summary)
            self.assertEqual(stdout.getvalue(), "")
            self.assertEqual(output.read_text(), "합성 검증 11행\n")
            self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)

    def test_report_writer_is_deterministic_and_private(self) -> None:
        synthetic_args = SimpleNamespace(
            synthetic=True, artifact_root=None, segment=None, output=None
        )
        stdout = io.StringIO()
        with patch("sys.stdout", stdout):
            panel.write_report(synthetic_args, {"z": 2, "a": 1})
        self.assertEqual('{"a":1,"z":2}\n', stdout.getvalue())

        with tempfile.TemporaryDirectory() as directory:
            private_dir = Path(directory) / "reports"
            output = private_dir / "report.json"
            owner_args = SimpleNamespace(
                synthetic=False,
                artifact_root=Path("/private/approved"),
                segment="evaluation",
                output=output,
            )
            panel.write_report(owner_args, {"rows": 11})
            self.assertEqual(0o700, stat.S_IMODE(private_dir.stat().st_mode))
            self.assertEqual(0o600, stat.S_IMODE(output.stat().st_mode))
            self.assertEqual('{"rows":11}\n', output.read_text())
            with self.assertRaises(panel.PanelError):
                panel.write_report(owner_args, {"rows": 12})

        owner_args.output = panel.REPOSITORY_ROOT / "forbidden.json"
        with self.assertRaises(panel.PanelError):
            panel.write_report(owner_args, {"rows": 11})


if __name__ == "__main__":
    unittest.main(verbosity=2)
