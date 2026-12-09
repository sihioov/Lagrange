#!/usr/bin/env python3
"""Instrument a scratch copy of the D1 rustc wrapper in place."""

import argparse
from pathlib import Path


UNIT_KEY = '''def unit_key(cache_id, command, unit, lock_digest):
    environment = {name: value for name, value in os.environ.items() if name not in VOLATILE_ENV}
    material = [cache_id, command, os.getcwd(), lock_digest, environment,
                [file_digest(path).hex() for path in unit.externs]]
    return hashlib.sha256(json.dumps(material, sort_keys=True).encode()).digest()
'''

PROBE = '''HISTORICAL_A_CACHE_ID = "0efad002765ee666afe26d3d11c37f3ffb192810d32ac809cb525d223980ca03"
HISTORICAL_B_CACHE_ID = "b0617ef2b3c362bc5eb4eb043f7cf7b990577356b0d2217c00bc5cac98f122e6"
# Verified unit key from the earlier A seed header.
HISTORICAL_A_UNIT_KEY = "b3e3f2daf197840c384e007ab0555655ac53d3fe4e9f1813984d40d71c1b8cf4"


def fingerprint_digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def fingerprint_seed(key):
    try:
        with open_regular(CACHE_DIR / "cache.bin", MAX_CACHE) as (seed, size):
            header = seed.read(HEADER.size)
            evidence = {"state": "invalid", "size": size,
                        "header_sha256": hashlib.sha256(header).hexdigest()}
            if len(header) != HEADER.size:
                return evidence
            magic, cached_key, dep_hash, meta_hash, rlib_hash, meta_size, rlib_size = HEADER.unpack(header)
            if (magic != MAGIC or not 0 < meta_size <= MAX_METADATA or not rlib_size
                    or HEADER.size + meta_size + rlib_size != size):
                return evidence
            seed.seek(0)
            return evidence | {
                "state": "present",
                "key": cached_key.hex(),
                "key_matches": cached_key == key,
                "payload_sha256": hashlib.file_digest(seed, "sha256").hexdigest(),
                "dep_info_sha256": dep_hash.hex(),
                "metadata_sha256": meta_hash.hex(),
                "rlib_sha256": rlib_hash.hex(),
            }
    except FileNotFoundError:
        return {"state": "missing"}
    except OSError:
        return {"state": "unreadable"}
    except ValueError:
        return {"state": "invalid"}


def fingerprint_historical_controls(material, seed):
    cache_id, command, cwd, lock, environment, extern_hashes = material
    key_sources = {
        "A": (HISTORICAL_A_CACHE_ID, HISTORICAL_A_UNIT_KEY),
        "B": (HISTORICAL_B_CACHE_ID, seed.get("key")),
    }
    controls = {}
    for label, (historical_id, seed_key) in key_sources.items():
        historical_env = environment | {
            name: historical_id for name in ("PAPER_D1_CACHE_ID", "RUST_ARTIFACT_CACHE_KEY")
            if environment.get(name) == cache_id
        }
        historical_material = [historical_id, command, cwd, lock, historical_env, extern_hashes]
        baseline_key = fingerprint_digest(historical_material)
        matches = ["as_observed"] if baseline_key == seed_key else []
        historical_env.pop("SHLVL", None)
        if fingerprint_digest(historical_material) == seed_key:
            matches.append("unset")
        for level in ("1", "2", "3", "4"):
            historical_env["SHLVL"] = level
            if fingerprint_digest(historical_material) == seed_key:
                matches.append(level)
        controls[label] = {"baseline_key": baseline_key, "matches": matches}
    return controls


def emit_fingerprint(material, key, output):
    cache_id, command, cwd, lock, environment, extern_hashes = material
    extern_args = option_values(command[1:], "--extern")
    command_without_extern_paths = [
        value.partition("=")[0] if previous == "--extern" else value
        for previous, value in zip((None, *command), command)
    ]
    seed = fingerprint_seed(key)
    evidence = {
        "format": "paper-d1-fingerprint-v1",
        "key": key.hex(),
        "seed": seed,
        "historical_controls": fingerprint_historical_controls(material, seed),
        "components": {
            "cache_id": fingerprint_digest(cache_id),
            "command": fingerprint_digest(command),
            "cwd": fingerprint_digest(cwd),
            "lock": lock,
            "environment": fingerprint_digest(environment),
            "externs": fingerprint_digest(extern_hashes),
        },
        "command_without_extern_paths": fingerprint_digest(command_without_extern_paths),
        "argv_sha256_prefixes": [fingerprint_digest(value)[:32] for value in command],
        "env_sha256_prefixes": {
            name if re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", name) else fingerprint_digest(name):
            fingerprint_digest(value)[:32]
            for name, value in environment.items()
        },
        "externs": [
            {"name": name, "path_sha256": fingerprint_digest(path), "sha256": digest}
            for value, digest in zip(extern_args, extern_hashes, strict=True)
            for name, _, path in [value.partition("=")]
        ],
    }
    encoded = json.dumps(evidence, sort_keys=True, separators=(",", ":"))
    print("PAPER_D1_FINGERPRINT=" + encoded, file=sys.stderr, flush=True)
    if output is not None:
        output = Path(output)
        try:
            with staged_file(output.parent) as (handle, temporary):
                os.fchmod(handle.fileno(), 0o644)
                handle.write((encoded + "\\n").encode())
                handle.close()
                temporary.replace(output)
        except OSError:
            raise SystemExit("D1 fingerprint could not be written") from None


'''


def instrument(wrapper, output, stop):
    source = wrapper.read_text(encoding="utf-8")
    if source.count(UNIT_KEY) != 1:
        raise SystemExit("D1 unit_key source does not match the expected wrapper")

    patched_key = UNIT_KEY.replace(
        "    return hashlib",
        "    key = hashlib",
    )
    patched_key += f"    emit_fingerprint(material, key, {output!r})\n"
    patched_key += "    raise SystemExit(86)\n" if stop else "    return key\n"
    patched = source.replace(UNIT_KEY, PROBE + patched_key)
    compile(patched, str(wrapper), "exec")
    wrapper.write_text(patched, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wrapper", type=Path)
    parser.add_argument("--output", help="also save the redacted JSON to this path")
    parser.add_argument("--stop-at-fingerprint", action="store_true",
                        help="exit 86 once the selected unit fingerprint has been recorded")
    args = parser.parse_args()
    instrument(args.wrapper, args.output, args.stop_at_fingerprint)


if __name__ == "__main__":
    main()
