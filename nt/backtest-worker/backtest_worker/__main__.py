"""CLI entry for the backtest worker (plan Todo 20).

    python -m backtest_worker run --request request.json \
        --output-dir artifacts --status-path run_status.json [--scratch dir]

A queue consumer (Todo 21) drives `Worker().run(...)` in-process or shells out
to this entrypoint; the isolated NT child is `python -m backtest_worker.simulate`
(never invoked directly by callers).
"""
from __future__ import annotations

import argparse
from datetime import date
import json
import sys
from pathlib import Path

from .worker import Worker


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lagrange Station NT backtest worker")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="run one isolated backtest and normalize its results")
    run.add_argument("--request", required=True, type=Path)
    run.add_argument("--output-dir", required=True, type=Path)
    run.add_argument("--status-path", required=True, type=Path)
    run.add_argument("--scratch", type=Path, default=None)
    run.add_argument("--keep-run-dir", action="store_true")

    member = sub.add_parser(
        "invited-member",
        help="publish offline synthetic ETF research and process private period-only reruns",
    )
    member_modes = member.add_mutually_exclusive_group(required=True)
    member_modes.add_argument("--once", action="store_true", help="attempt EOD once and drain queued reruns")
    member_modes.add_argument("--serve", action="store_true", help="run the continuous EOD and rerun loop")
    member_modes.add_argument("--status", action="store_true", help="show public EOD schedule state")
    member_modes.add_argument("--healthcheck", action="store_true", help="check isolated DB and schema")
    member.add_argument("--as-of", type=date.fromisoformat, default=None)
    member.add_argument("--retry", action="store_true", help="retry the failed EOD target once")
    args = parser.parse_args(argv)

    if args.command == "invited-member":
        if args.as_of is not None and not args.once:
            parser.error("--as-of requires --once")
        if args.retry and not args.once:
            parser.error("--retry requires --once")
        try:
            from .invited_member import InvitedMemberWorker

            worker = InvitedMemberWorker()
            if args.healthcheck:
                worker.healthcheck()
                print("ok")
                return 0
            if args.status:
                print(json.dumps(worker.status(), sort_keys=True))
                return 0
            if args.serve:
                worker.serve()
                return 0
            result = worker.run_once(as_of=args.as_of, retry=args.retry)
            print(json.dumps(result, sort_keys=True))
            return 1 if result["eod"].startswith("failed:") or result["runs_failed"] else 0
        except Exception as error:  # do not expose DB or child-process error prose
            code = getattr(error, "code", None)
            print(f"invited-member: {code or type(error).__name__}", file=sys.stderr)
            return 1

    request = json.loads(args.request.read_text(encoding="utf-8"))
    outcome = Worker(scratch=args.scratch, keep_run_dir=args.keep_run_dir).run(
        request, output_dir=args.output_dir, status_path=args.status_path
    )
    print(json.dumps(outcome.to_dict(), sort_keys=True))
    return 0 if outcome.state == "SUCCEEDED" else 1


if __name__ == "__main__":
    sys.exit(main())
