#!/usr/bin/env python3

from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import math
import os
import re
import stat
import subprocess
import sys
import threading
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from statistics import stdev
from typing import Any, Callable


INSTRUMENTS = (
    "069500.KRX",
    "102110.KRX",
    "114260.KRX",
    "132030.KRX",
    "133690.KRX",
    "143850.KRX",
    "148070.KRX",
    "153130.KRX",
    "192090.KRX",
    "195930.KRX",
    "229200.KRX",
)
SESSION_COUNT = 2452
ROW_COUNT = SESSION_COUNT * len(INSTRUMENTS)
CALENDAR_SHA256 = "sha256:d50285a87444939033fa2ff5291ce41bfa1b67fbdf6ddace2d959aeedc901ef6"
CALENDAR_START = "2016-08-29"
CALENDAR_END = "2026-08-28"
WEEKDAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
PIN_NAMES = frozenset(
    (
        "candidate_content_sha256",
        "artifact_manifest_sha256",
        "stage5_manifest_sha256",
        "action_manifest_sha256",
        "approval_registry_sha256",
    )
)
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


class PanelError(Exception):
    """A sanitized, stable panel failure code."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class Row:
    session_date: str
    instrument_id: str
    raw_open: str
    raw_high: str
    raw_low: str
    raw_close: str
    raw_volume: int
    adjusted_close: str
    momentum_12_1: float | None
    return_12m: float | None
    vol_60: float | None


@dataclass(frozen=True)
class Panel:
    source: str
    rows: tuple[Row, ...]
    pins: dict[str, str]
    calendar_sha256: str


def _read_calendar(repository_root: Path = REPOSITORY_ROOT) -> tuple[tuple[str, ...], str]:
    calendar_dir = repository_root / "data" / "calendars" / "xkrx"
    try:
        manifest_bytes = (calendar_dir / "manifest.json").read_bytes()
        calendar_bytes = (calendar_dir / "calendar.json").read_bytes()
        manifest = json.loads(manifest_bytes)
        payload = json.loads(calendar_bytes)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, TypeError):
        raise PanelError("CALENDAR_REJECTED") from None

    if not isinstance(manifest, dict) or not isinstance(payload, dict):
        raise PanelError("CALENDAR_REJECTED")
    observed_hash = "sha256:" + hashlib.sha256(calendar_bytes).hexdigest()
    if (
        observed_hash != CALENDAR_SHA256
        or manifest.get("artifact") != "calendar.json"
        or manifest.get("artifact_sha256") != observed_hash
        or manifest.get("session_count") != SESSION_COUNT
        or manifest.get("range") != {"start": CALENDAR_START, "end": CALENDAR_END}
        or payload.get("calendar_id") != "xkrx-historical-session-dates"
        or payload.get("exchange") != "KRX"
        or payload.get("range") != {"start": CALENDAR_START, "end": CALENDAR_END}
    ):
        raise PanelError("CALENDAR_REJECTED")

    sessions = payload.get("sessions")
    if not isinstance(sessions, list) or len(sessions) != SESSION_COUNT:
        raise PanelError("CALENDAR_REJECTED")
    session_dates = []
    for item in sessions:
        if (
            not isinstance(item, dict)
            or set(item) != {"date", "weekday"}
            or not isinstance(item["date"], str)
            or not _is_iso_date(item["date"])
            or not isinstance(item["weekday"], str)
            or WEEKDAY_NAMES[date.fromisoformat(item["date"]).weekday()] != item["weekday"]
        ):
            raise PanelError("CALENDAR_REJECTED")
        session_dates.append(item["date"])
    if not session_dates:
        raise PanelError("CALENDAR_REJECTED")
    if session_dates[0] != CALENDAR_START or session_dates[-1] != CALENDAR_END:
        raise PanelError("CALENDAR_REJECTED")
    if tuple(session_dates) != tuple(sorted(set(session_dates))):
        raise PanelError("CALENDAR_REJECTED")
    return tuple(session_dates), observed_hash


def _is_iso_date(value: str) -> bool:
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _price(value: object) -> Decimal:
    if not isinstance(value, str) or not re.fullmatch(r"(?:0|[1-9][0-9]*)\.[0-9]{4}", value):
        raise PanelError("PANEL_INVALID")
    try:
        parsed = Decimal(value)
    except InvalidOperation:
        raise PanelError("PANEL_INVALID") from None
    if not parsed.is_finite() or parsed <= 0:
        raise PanelError("PANEL_INVALID")
    return parsed


def _validate_panel(panel: Panel, sessions: tuple[str, ...]) -> None:
    if panel.source not in ("SYNTHETIC", "OWNER_ONLY"):
        raise PanelError("PANEL_INVALID")
    if panel.calendar_sha256 != CALENDAR_SHA256 or len(panel.rows) != ROW_COUNT:
        raise PanelError("PANEL_INVALID")
    if panel.source == "SYNTHETIC":
        if panel.pins != {"synthetic_contract": "aq04a-v1"}:
            raise PanelError("PANEL_INVALID")
    elif set(panel.pins) != PIN_NAMES or any(
        not isinstance(value, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", value)
        for value in panel.pins.values()
    ):
        raise PanelError("PANEL_INVALID")

    expected = ((session, instrument) for session in sessions for instrument in INSTRUMENTS)
    for row, key in zip(panel.rows, expected, strict=True):
        if (row.session_date, row.instrument_id) != key:
            raise PanelError("PANEL_INVALID")
        if not _is_iso_date(row.session_date):
            raise PanelError("PANEL_INVALID")
        raw_open = _price(row.raw_open)
        raw_high = _price(row.raw_high)
        raw_low = _price(row.raw_low)
        raw_close = _price(row.raw_close)
        if not (raw_low <= raw_open <= raw_high and raw_low <= raw_close <= raw_high):
            raise PanelError("PANEL_INVALID")
        adjusted_close = _price(row.adjusted_close)
        if raw_close != adjusted_close:
            raise PanelError("PANEL_INVALID")
        if type(row.raw_volume) is not int or not 0 <= row.raw_volume <= 2**64 - 1:
            raise PanelError("PANEL_INVALID")
        for value in (row.momentum_12_1, row.return_12m, row.vol_60):
            if value is not None and (
                type(value) is not float or not math.isfinite(value)
            ):
                raise PanelError("PANEL_INVALID")


def _month_end_back(session: date, months: int) -> date:
    month_index = session.year * 12 + session.month - 1 - months
    year, zero_month = divmod(month_index, 12)
    month = zero_month + 1
    if month == 12:
        next_month = date(year + 1, 1, 1)
    else:
        next_month = date(year, month + 1, 1)
    return date.fromordinal(next_month.toordinal() - 1)


def _synthetic_panel(sessions: tuple[str, ...], calendar_sha256: str) -> Panel:
    session_dates = tuple(date.fromisoformat(value) for value in sessions)
    closes: dict[str, list[int]] = {instrument: [] for instrument in INSTRUMENTS}
    opens: dict[str, list[int]] = {instrument: [] for instrument in INSTRUMENTS}
    volumes: dict[str, list[int]] = {instrument: [] for instrument in INSTRUMENTS}
    returns: dict[str, list[float]] = {instrument: [] for instrument in INSTRUMENTS}

    for symbol_index, instrument in enumerate(INSTRUMENTS):
        previous = (100 + symbol_index * 17) * 10_000
        for index in range(SESSION_COUNT):
            digest = hashlib.sha256(f"aq04a-v1:{index}:{symbol_index}".encode()).digest()
            daily_tenths_bps = 30 + int.from_bytes(digest[:4], "big") % 1201 - 600
            opening_tenths_bps = int.from_bytes(digest[4:8], "big") % 201 - 100
            opening = max(1, (previous * (100_000 + opening_tenths_bps) + 50_000) // 100_000)
            close = max(1, (previous * (100_000 + daily_tenths_bps) + 50_000) // 100_000)
            opens[instrument].append(opening)
            closes[instrument].append(close)
            volumes[instrument].append(
                100_000 + int.from_bytes(digest[8:12], "big") % 10_000_000
            )
            if index:
                returns[instrument].append(math.log(close / previous))
            previous = close

    month_refs: dict[tuple[int, int], int | None] = {}
    for index, session in enumerate(session_dates):
        for months in (1, 12):
            target = _month_end_back(session, months).isoformat()
            ref_index = bisect.bisect_right(sessions, target) - 1
            month_refs[index, months] = ref_index if ref_index >= 0 else None

    rows: list[Row] = []
    for index, session in enumerate(sessions):
        for instrument in INSTRUMENTS:
            close_series = closes[instrument]
            ref_1m = month_refs[index, 1]
            ref_12m = month_refs[index, 12]
            momentum = (
                float(close_series[ref_1m] / close_series[ref_12m] - 1.0)
                if ref_1m is not None and ref_12m is not None
                else None
            )
            return_12m = (
                float(close_series[index] / close_series[ref_12m] - 1.0)
                if ref_12m is not None
                else None
            )
            trailing = returns[instrument][max(0, index - 60) : index]
            vol_60 = float(math.sqrt(252.0) * stdev(trailing)) if len(trailing) == 60 else None
            rows.append(
                Row(
                    session_date=session,
                    instrument_id=instrument,
                    raw_open=_format_price(opens[instrument][index]),
                    raw_high=_format_price(max(opens[instrument][index], close_series[index])),
                    raw_low=_format_price(min(opens[instrument][index], close_series[index])),
                    raw_close=_format_price(close_series[index]),
                    raw_volume=volumes[instrument][index],
                    adjusted_close=_format_price(close_series[index]),
                    momentum_12_1=momentum,
                    return_12m=return_12m,
                    vol_60=vol_60,
                )
            )

    panel = Panel(
        source="SYNTHETIC",
        rows=tuple(rows),
        pins={"synthetic_contract": "aq04a-v1"},
        calendar_sha256=calendar_sha256,
    )
    _validate_panel(panel, sessions)
    return panel


def _format_price(units: int) -> str:
    whole, fraction = divmod(units, 10_000)
    return f"{whole}.{fraction:04d}"


def _expected_pins() -> dict[str, str]:
    path = REPOSITORY_ROOT / "configs" / "evidence" / "kis-historical-price-only-v3-approved-artifacts.json"
    try:
        registry_bytes = path.read_bytes()
        registry = json.loads(registry_bytes)
        if (
            not isinstance(registry, dict)
            or registry.get("schema_id") != "kis-historical-price-only-v3-approval-registry"
            or registry.get("schema_version") != 1
        ):
            raise ValueError
        records = registry["approved_artifacts"]
        if not isinstance(registry, dict) or len(records) != 1:
            raise ValueError
        record = records[0]
        pins = {
            "candidate_content_sha256": record["candidate_content_sha256"],
            "artifact_manifest_sha256": record["artifact_manifest_sha256"],
            "stage5_manifest_sha256": record["price_source"]["manifest_line_sha256"],
            "action_manifest_sha256": record["action_source"]["manifest_line_sha256"],
            "approval_registry_sha256": "sha256:" + hashlib.sha256(registry_bytes).hexdigest(),
        }
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError):
        raise PanelError("APPROVAL_REGISTRY_REJECTED") from None
    if set(pins) != PIN_NAMES or any(
        not isinstance(value, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", value)
        for value in pins.values()
    ):
        raise PanelError("APPROVAL_REGISTRY_REJECTED")
    return pins


def verified_binary(name: str) -> Path:
    """Return the requested helper only after matching its configured SHA-256."""
    env_names = {
        "aq_panel": ("AQ_PANEL_BIN", "AQ_PANEL_SHA256"),
        "aq_replay": ("AQ_REPLAY_BIN", "AQ_REPLAY_SHA256"),
    }
    if name not in env_names:
        raise PanelError("BINARY_NOT_VERIFIED")
    path_name, hash_name = env_names[name]
    path_value, expected = os.environ.get(path_name), os.environ.get(hash_name)
    if not path_value or not expected:
        raise PanelError("BINARY_NOT_VERIFIED")
    path = Path(path_value)
    if not path.is_absolute():
        raise PanelError("BINARY_NOT_VERIFIED")
    try:
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode) or not os.access(path, os.X_OK):
            raise PanelError("BINARY_NOT_VERIFIED")
        digest = hashlib.sha256()
        with path.open("rb") as binary:
            for block in iter(lambda: binary.read(1024 * 1024), b""):
                digest.update(block)
        after = path.stat()
    except OSError:
        raise PanelError("BINARY_NOT_VERIFIED") from None
    observed_identity = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
    final_identity = (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
    normalized = expected if expected.startswith("sha256:") else f"sha256:{expected}"
    if (
        observed_identity != final_identity
        or not re.fullmatch(r"sha256:[0-9a-f]{64}", normalized)
        or digest.hexdigest() != normalized.removeprefix("sha256:")
    ):
        raise PanelError("BINARY_NOT_VERIFIED")
    return path


def _read_child_pipe(
    process: subprocess.Popen[bytes], read_fd: int
) -> tuple[bytes, bytes, bytes, int]:
    chunks: list[bytes] = []
    read_error: list[bool] = []

    def drain() -> None:
        try:
            while True:
                chunk = os.read(read_fd, 64 * 1024)
                if not chunk:
                    return
                chunks.append(chunk)
        except OSError:
            read_error.append(True)

    reader = threading.Thread(target=drain, daemon=True)
    reader.start()
    stdout, stderr = process.communicate()
    reader.join()
    os.close(read_fd)
    return b"".join(chunks), stdout, stderr, process.returncode if not read_error else 1


def _decode_child_output(
    data: bytes, expected_pins: dict[str, str] | None = None
) -> tuple[dict[str, Any], tuple[Row, ...]]:
    try:
        lines = data.splitlines()
        if len(lines) != ROW_COUNT + 1:
            raise ValueError

        def strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
            result: dict[str, Any] = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError
                result[key] = value
            return result

        header = json.loads(lines[0], object_pairs_hook=strict_object)
        if (
            set(header) != {"record", "source", "pins", "prefix_verified"}
            or header["record"] != "metadata"
            or header["source"] != "OWNER_ONLY"
            or type(header["prefix_verified"]) is not bool
            or set(header["pins"]) != PIN_NAMES
            or header["pins"] != (expected_pins if expected_pins is not None else _expected_pins())
            or any(
                not isinstance(value, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", value)
                for value in header["pins"].values()
            )
        ):
            raise ValueError
        expected_fields = {
            "session_date",
            "instrument_id",
            "raw_open",
            "raw_high",
            "raw_low",
            "raw_close",
            "raw_volume",
            "adjusted_close",
            "momentum_12_1",
            "return_12m",
            "vol_60",
        }
        rows = []
        for line in lines[1:]:
            value = json.loads(line, object_pairs_hook=strict_object)
            if set(value) != expected_fields:
                raise ValueError
            rows.append(Row(**value))
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError, KeyError):
        raise PanelError("CHILD_OUTPUT_INVALID") from None
    return header, tuple(rows)


def _load_owner_panel(artifact_root: Path, verify_prefix: bool = False) -> Panel:
    if not isinstance(artifact_root, Path):
        raise PanelError("ARTIFACT_REJECTED")
    try:
        root = artifact_root.resolve()
    except (OSError, RuntimeError):
        raise PanelError("ARTIFACT_REJECTED") from None
    sessions, calendar_hash = _read_calendar()
    expected_pins = _expected_pins()
    binary = verified_binary("aq_panel")
    binary_sha = os.environ["AQ_PANEL_SHA256"]
    if not binary_sha.startswith("sha256:"):
        binary_sha = f"sha256:{binary_sha}"

    read_fd = write_fd = -1
    try:
        read_fd, write_fd = os.pipe()
        if read_fd <= 2 or write_fd <= 2:
            raise PanelError("OUTPUT_PIPE_REJECTED")
        env = os.environ.copy()
        env["AQ_PANEL_FD"] = str(write_fd)
        command = [
            str(binary),
            "--artifact-root",
            str(root),
            "--binary-sha256",
            binary_sha,
        ]
        if verify_prefix:
            command.append("--verify-prefix")
        process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            pass_fds=(write_fd,),
        )
        os.close(write_fd)
        write_fd = -1
        data, stdout, stderr, return_code = _read_child_pipe(process, read_fd)
        read_fd = -1
    except PanelError:
        raise
    except (OSError, ValueError, subprocess.SubprocessError):
        raise PanelError("CHILD_FAILED") from None
    finally:
        for fd in (read_fd, write_fd):
            if fd >= 0:
                try:
                    os.close(fd)
                except OSError:
                    pass

    if return_code != 0:
        allowed = {
            b"AQ_PANEL_ERROR=ARGUMENTS",
            b"AQ_PANEL_ERROR=BINARY_IDENTITY",
            b"AQ_PANEL_ERROR=OUTPUT_PIPE",
            b"AQ_PANEL_ERROR=ARTIFACT_APPROVAL",
            b"AQ_PANEL_ERROR=V3_CONTRACT",
            b"AQ_PANEL_ERROR=FACTOR_SNAPSHOT",
            b"AQ_PANEL_ERROR=PREFIX_MISMATCH",
            b"AQ_PANEL_ERROR=OUTPUT_FAILURE",
        }
        code = next(
            (line for line in stderr.splitlines() if line in allowed),
            b"AQ_PANEL_ERROR=CHILD_FAILED",
        )
        raise PanelError(code.decode("ascii").removeprefix("AQ_PANEL_ERROR="))
    expected_summary = (
        b"aq_panel source=OWNER_ONLY sessions=2452 instruments=11 rows=26972 prefix_verified="
        + (b"true" if verify_prefix else b"false")
        + b"\n"
    )
    if stdout != expected_summary:
        raise PanelError("CHILD_OUTPUT_INVALID")
    header, rows = _decode_child_output(data, expected_pins)
    if header["prefix_verified"] != verify_prefix:
        raise PanelError("PREFIX_MISMATCH")
    panel = Panel(
        source="OWNER_ONLY",
        rows=rows,
        pins=header["pins"],
        calendar_sha256=calendar_hash,
    )
    _validate_panel(panel, sessions)
    return panel


def load_panel(artifact_root: Path | None) -> Panel:
    """Load the explicit synthetic panel or the approved owner-only artifact."""
    if artifact_root is None:
        sessions, calendar_hash = _read_calendar()
        return _synthetic_panel(sessions, calendar_hash)
    return _load_owner_panel(artifact_root)


def report_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ETF11 research report input")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--synthetic", action="store_true")
    source.add_argument("--artifact-root", type=Path)
    parser.add_argument("--segment", choices=("exploration", "evaluation"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--summary", action="store_true", help="한글 요약표로 출력합니다. 기본값은 JSON입니다.")
    args = parser.parse_args(argv)
    if args.synthetic:
        if args.artifact_root is not None or args.segment is not None or args.output is not None:
            parser.error("synthetic mode accepts no segment or output")
    elif args.segment is None or args.output is None:
        parser.error("real mode requires --segment and --output")
    return args


def report_error(error: PanelError) -> str:
    hints = {
        "ARTIFACT_APPROVAL": "승인한 v3 자료와 읽기 권한을 확인하세요.",
        "BINARY_NOT_VERIFIED": "실행 파일의 절대 경로와 SHA-256을 확인하세요.",
        "CALENDAR_REJECTED": "XKRX 거래일 파일과 해시를 확인하세요.",
        "REPORT_DIRECTORY_REJECTED": "본인 소유의 권한 0700 디렉터리를 지정하세요.",
        "REPORT_PATH_REJECTED": "저장소 밖의 새 출력 파일을 지정하세요.",
    }
    hint = hints.get(error.code, "입력과 출력 설정을 확인하세요.")
    return f"panel error: {error.code} — {hint}"


def write_report(
    args: argparse.Namespace,
    result: dict[str, Any],
    *,
    render_summary: Callable[[dict[str, Any]], str] | None = None,
) -> None:
    """Write either format to the same source-specific destination."""
    try:
        if getattr(args, "summary", False):
            if render_summary is None:
                raise PanelError("SUMMARY_UNAVAILABLE")
            text = render_summary(result).rstrip("\n")
        else:
            text = json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
        payload = (text + "\n").encode("utf-8")
    except (TypeError, ValueError):
        raise PanelError("REPORT_INVALID") from None

    if getattr(args, "synthetic", False):
        if (
            getattr(args, "artifact_root", None) is not None
            or getattr(args, "segment", None) is not None
            or getattr(args, "output", None) is not None
        ):
            raise PanelError("REPORT_ARGUMENTS")
        try:
            sys.stdout.write(payload.decode("utf-8"))
            sys.stdout.flush()
        except (AttributeError, OSError):
            raise PanelError("REPORT_WRITE_FAILED") from None
        return

    output = getattr(args, "output", None)
    segment = getattr(args, "segment", None)
    if (
        not isinstance(getattr(args, "artifact_root", None), Path)
        or not isinstance(output, Path)
        or segment not in ("exploration", "evaluation")
    ):
        raise PanelError("REPORT_ARGUMENTS")
    try:
        target = output.resolve()
    except (OSError, RuntimeError):
        raise PanelError("REPORT_PATH_REJECTED") from None
    root = REPOSITORY_ROOT.resolve()
    if target == root or root in target.parents:
        raise PanelError("REPORT_PATH_REJECTED")
    directory = target.parent
    try:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        directory = directory.resolve(strict=True)
        if directory == root or root in directory.parents:
            raise PanelError("REPORT_PATH_REJECTED")
        info = directory.stat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise PanelError("REPORT_DIRECTORY_REJECTED")
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        fd = os.open(target, flags, 0o600)
        try:
            os.fchmod(fd, 0o600)
            info = os.fstat(fd)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) != 0o600
            ):
                raise PanelError("REPORT_FILE_REJECTED")
            report_file = os.fdopen(fd, "wb")
            fd = -1
            with report_file as report:
                report.write(payload)
                report.flush()
                os.fsync(report.fileno())
        except PanelError:
            if fd >= 0:
                os.close(fd)
            try:
                target.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        except OSError:
            if fd >= 0:
                os.close(fd)
            try:
                target.unlink(missing_ok=True)
            except OSError:
                pass
            raise PanelError("REPORT_WRITE_FAILED") from None
    except PanelError:
        raise
    except OSError:
        raise PanelError("REPORT_PATH_REJECTED") from None


def _panel_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate the shared ETF11 research panel")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--synthetic", action="store_true")
    source.add_argument("--artifact-root", type=Path)
    parser.add_argument("--verify-prefix", action="store_true")
    args = parser.parse_args(argv)
    if args.verify_prefix and args.synthetic:
        parser.error("prefix verification requires the approved owner-only input")
    return args


def main(argv: list[str] | None = None) -> int:
    try:
        args = _panel_args(argv)
        panel = (
            _synthetic_panel(*_read_calendar())
            if args.synthetic
            else _load_owner_panel(args.artifact_root, verify_prefix=args.verify_prefix)
        )
        summary = {
            "calendar_sha256": panel.calendar_sha256,
            "instruments": len(INSTRUMENTS),
            "rows": len(panel.rows),
            "sessions": SESSION_COUNT,
            "source": panel.source,
        }
        print(json.dumps(summary, sort_keys=True, separators=(",", ":")))
        return 0
    except PanelError as error:
        print(f"panel error: {error.code}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
