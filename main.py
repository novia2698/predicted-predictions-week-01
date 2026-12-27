#!/usr/bin/env python3
"""Sandbox entrypoint for the predicted-predictions-week-01 entry.

The grading sandbox is offline and scores nothing this program computes:
it only needs PREDICTED.json, the bind-by-receipt file committed at the
repository root, copied byte-for-byte into the output directory.  The live
trading bot (bot.py) runs outside the sandbox on the entrant's machine.
"""

import json
import os
import shutil
import sys
from pathlib import Path


def output_dir() -> Path:
    """Where the grader expects PREDICTED.json to land."""
    for var in ("MAKEFUN_OUTPUT_DIR", "OUTPUT_DIR"):
        value = os.environ.get(var)
        if value:
            return Path(value)
    return Path("/output")


def main() -> int:
    here = Path(__file__).resolve().parent
    source = here / "PREDICTED.json"
    if not source.is_file():
        print(f"missing bind file: {source}", file=sys.stderr)
        return 1

    # Validate before copying so a corrupt bind file fails loudly here
    # rather than silently producing an unscorable output.
    payload = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or "handle" not in payload:
        print("PREDICTED.json must be an object with a handle", file=sys.stderr)
        return 1

    # Deterministic output: the same committed bytes on every run, which
    # is what the grader's two-execution check compares.
    target_dir = output_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / "PREDICTED.json"
    shutil.copyfile(source, target)
    print(f"wrote {target} ({target.stat().st_size} bytes) for {payload['handle']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
