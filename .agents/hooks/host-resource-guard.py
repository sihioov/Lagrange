#!/usr/bin/env python3
"""Antigravity PreToolUse hook enforcing Option A local Cargo and host disk/RAM guards."""

from __future__ import annotations

import json
import os
import re
import shlex
import sys

SAFE_CARGO_SUBCOMMANDS = frozenset({
    "clean",
    "fmt",
    "help",
    "locate-project",
    "login",
    "logout",
    "metadata",
    "owner",
    "pkgid",
    "read-manifest",
    "search",
    "tree",
    "verify-project",
    "version",
    "yank",
})

FORBIDDEN_BROAD_FLAGS = frozenset({
    "--all",
    "--all-targets",
    "--benches",
    "--bins",
    "--examples",
    "--tests",
    "--workspace",
})

WRAPPER_PREFIXES = frozenset({"env", "nice", "ionice", "time", "nohup", "command"})
HEAVY_WRITE_TOKENS = frozenset({"docker", "npm", "uv", "pip", "playwright", "cargo", "rustc"})

MIN_ROOT_FREE_GIB = 20.0
MAX_ROOT_USED_PCT = 85.0
MIN_DATA_FREE_GIB = 30.0
MAX_TMP_USED_PCT = 50.0
MIN_MEM_AVAIL_MIB = 3072.0


def emit(decision: str | None = None, reason: str | None = None) -> None:
    if decision is None:
        sys.stdout.write("{}\n")
    else:
        payload = {"decision": decision}
        if reason:
            payload["reason"] = reason
        sys.stdout.write(json.dumps(payload) + "\n")
    sys.exit(0)


def fs_stats(path: str) -> tuple[float, float]:
    st = os.statvfs(path)
    total = st.f_blocks * st.f_frsize
    avail = st.f_bavail * st.f_frsize
    free_gib = avail / (1024**3)
    used_pct = ((total - avail) / total * 100.0) if total > 0 else 100.0
    return free_gib, used_pct


def mem_available_mib() -> float | None:
    if not os.path.exists("/proc/meminfo"):
        return None
    with open("/proc/meminfo", encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) / 1024.0
    return None


def split_shell_segments(cmd: str) -> list[list[str]]:
    lexer = shlex.shlex(cmd, posix=True, punctuation_chars=";|&()")
    lexer.whitespace_split = True
    tokens = list(lexer)
    segments: list[list[str]] = []
    cur: list[str] = []
    seps = {";", "&&", "||", "|", "&", "(", ")", "\n"}
    for tok in tokens:
        if tok in seps:
            if cur:
                segments.append(cur)
                cur = []
        else:
            cur.append(tok)
    if cur:
        segments.append(cur)
    return segments


def strip_wrappers(seg: list[str]) -> tuple[dict[str, str], list[str]]:
    env_vars: dict[str, str] = {}
    i = 0
    while i < len(seg):
        tok = seg[i]
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", tok):
            k, v = tok.split("=", 1)
            env_vars[k] = v
            i += 1
            continue
        if tok == "export":
            i += 1
            while i < len(seg) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", seg[i]):
                k, v = seg[i].split("=", 1)
                env_vars[k] = v
                i += 1
            return env_vars, []
        if tok in WRAPPER_PREFIXES:
            i += 1
            while i < len(seg) and seg[i].startswith("-"):
                if seg[i] in ("-n", "-c", "-u") and i + 1 < len(seg):
                    i += 2
                else:
                    i += 1
            continue
        if tok == "flock":
            i += 1
            while i < len(seg) and seg[i].startswith("-"):
                if seg[i] in ("-w", "-E") and i + 1 < len(seg):
                    i += 2
                else:
                    i += 1
            if i < len(seg):
                i += 1
            continue
        if tok == "timeout":
            i += 1
            while i < len(seg) and seg[i].startswith("-"):
                i += 1
            if i < len(seg):
                i += 1
            continue
        break
    return env_vars, seg[i:]


def parse_cargo_subcommand(args: list[str]) -> tuple[str | None, list[str]]:
    i = 0
    if i < len(args) and args[i].startswith("+"):
        i += 1
    while i < len(args):
        tok = args[i]
        if tok in ("-h", "--help", "-V", "--version", "--list"):
            return "version", []
        if tok in ("--color", "--config", "-C", "-Z"):
            i += 2
            continue
        if tok.startswith("-"):
            i += 1
            continue
        return tok, args[i + 1 :]
    return None, []


def inspect_command(cmd: str) -> str | None:
    try:
        segments = split_shell_segments(cmd)
    except ValueError:
        return None

    exported_env: dict[str, str] = {}
    uses_heavy_tool = False

    for seg in segments:
        seg_env, rest = strip_wrappers(seg)
        if not rest:
            exported_env.update(seg_env)
            continue
        merged_env = {**exported_env, **seg_env}

        base = os.path.basename(rest[0])
        if base in ("bash", "sh", "zsh") and "-c" in rest:
            c_idx = rest.index("-c")
            if c_idx + 1 < len(rest):
                nested = inspect_command(rest[c_idx + 1])
                if nested:
                    return nested

        if base in HEAVY_WRITE_TOKENS:
            uses_heavy_tool = True

        if base == "cargo":
            subcmd, sub_args = parse_cargo_subcommand(rest[1:])
            if subcmd is None or subcmd in SAFE_CARGO_SUBCOMMANDS:
                continue
            allow = merged_env.get("ALLOW_LOCAL_CARGO") or os.environ.get("ALLOW_LOCAL_CARGO")
            if allow != "1":
                return (
                    f"Local 'cargo {subcmd}' is disabled by default on this 14 GiB production-shared host "
                    "(Option A guard). Run 'cargo fmt --all -- --check' locally and push to a branch for "
                    "GitHub Actions CI. If explicitly authorized for a single target, re-run with "
                    "ALLOW_LOCAL_CARGO=1 (never --tests, --all-targets, or --workspace)."
                )
            cargo_args = sub_args[: sub_args.index("--")] if "--" in sub_args else sub_args
            target_dir = merged_env.get("CARGO_TARGET_DIR") or os.environ.get("CARGO_TARGET_DIR")
            i = 0
            while i < len(cargo_args):
                tok = cargo_args[i]
                if tok in FORBIDDEN_BROAD_FLAGS:
                    return (
                        f"Broad target flag '{tok}' is forbidden locally on this 14 GiB host. "
                        "Use a single target (--test <name>, --bin <name>, or --example <name>) "
                        "or run GitHub Actions CI."
                    )
                if tok == "--target-dir" and i + 1 < len(cargo_args):
                    target_dir = cargo_args[i + 1]
                    i += 2
                    continue
                if tok.startswith("--target-dir="):
                    target_dir = tok.split("=", 1)[1]
                if tok in ("-j", "--jobs") and i + 1 < len(cargo_args):
                    if cargo_args[i + 1].isdigit() and int(cargo_args[i + 1]) > 2:
                        return f"'{tok} {cargo_args[i + 1]}' exceeds the 14 GiB host limit of 2 build jobs."
                    i += 2
                    continue
                if tok.startswith("--jobs=") and tok.split("=", 1)[1].isdigit():
                    if int(tok.split("=", 1)[1]) > 2:
                        return f"'{tok}' exceeds the 14 GiB host limit of 2 build jobs."
                elif tok.startswith("-j") and len(tok) > 2 and tok[2:].isdigit():
                    if int(tok[2:]) > 2:
                        return f"'{tok}' exceeds the 14 GiB host limit of 2 build jobs."
                i += 1

            if target_dir and os.path.isdir("/data"):
                resolved = os.path.realpath(os.path.expanduser(target_dir))
                if not (resolved == "/data/.cargo-target" or resolved.startswith("/data/")):
                    return (
                        f"CARGO_TARGET_DIR '{target_dir}' resolves outside /data/. "
                        "Keep local Rust build artifacts under /data/."
                    )
            avail_mib = mem_available_mib()
            if avail_mib is not None and avail_mib < MIN_MEM_AVAIL_MIB:
                return (
                    f"Available RAM is too low for local cargo ({avail_mib:.0f} MiB < "
                    f"{MIN_MEM_AVAIL_MIB:.0f} MiB). Use GitHub Actions CI."
                )

    if uses_heavy_tool and sys.platform.startswith("linux"):
        root_free, root_pct = fs_stats("/")
        if root_free < MIN_ROOT_FREE_GIB or root_pct >= MAX_ROOT_USED_PCT:
            return (
                f"Root filesystem '/' headroom too low ({root_free:.1f} GiB free, {root_pct:.1f}% used; "
                f"require >= {MIN_ROOT_FREE_GIB:.0f} GiB free and < {MAX_ROOT_USED_PCT:.0f}% used)."
            )
        if os.path.isdir("/data"):
            data_free, _ = fs_stats("/data")
            if data_free < MIN_DATA_FREE_GIB:
                return (
                    f"'/data' free space too low ({data_free:.1f} GiB free; "
                    f"require >= {MIN_DATA_FREE_GIB:.0f} GiB)."
                )
        if os.path.isdir("/tmp"):
            _, tmp_pct = fs_stats("/tmp")
            if tmp_pct >= MAX_TMP_USED_PCT:
                return (
                    f"'/tmp' (tmpfs) usage too high ({tmp_pct:.1f}% used; "
                    f"require < {MAX_TMP_USED_PCT:.0f}%)."
                )
    return None


def main() -> None:
    if os.environ.get("CI") == "true":
        emit()
    try:
        payload = json.load(sys.stdin)
    except Exception:
        emit()
    tool_call = payload.get("toolCall") if isinstance(payload, dict) else None
    if not isinstance(tool_call, dict) or tool_call.get("name") != "run_command":
        emit()
    args = tool_call.get("args")
    cmd = args.get("CommandLine") if isinstance(args, dict) else None
    if not isinstance(cmd, str) or not cmd.strip():
        emit()
    reason = inspect_command(cmd)
    if reason:
        emit("deny", reason)
    emit()


if __name__ == "__main__":
    main()
