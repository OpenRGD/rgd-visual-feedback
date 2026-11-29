#!/usr/bin/env python3
"""OpenRGD eye composition — synthetic OFFLINE policy preview, never hardware."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rgd_visual.eye_composition import compose_preview  # noqa: E402
from rgd_visual.expression_packs import load_pack  # noqa: E402
from rgd_visual.preview_json import load_preview_json  # noqa: E402


def read_bounded(path: Path, *, limit: int = 16 * 1024) -> dict:
    data = load_preview_json(path, limit=limit)
    if not isinstance(data, dict):
        raise ValueError("Composition input must be a JSON object")
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description="OpenRGD generic eyes — composition preview ONLY")
    parser.add_argument("--pack", type=Path, default=ROOT / "packs/eyes/core-v0.1.json")
    parser.add_argument("--input", type=Path,
                        default=ROOT / "examples/expressions/eye-composition-speaking-friendly.synthetic.json")
    args = parser.parse_args()
    try:
        result = compose_preview(load_pack(args.pack), read_bounded(args.input))
        output = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    except (OSError, ValueError, TypeError, KeyError, RecursionError, OverflowError):
        print("Invalid synthetic composition; no output emitted", file=sys.stderr)
        raise SystemExit(2)
    print(output)


if __name__ == "__main__":
    main()
