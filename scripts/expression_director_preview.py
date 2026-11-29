#!/usr/bin/env python3
"""Offline director timeline runner. No live input or automatic scheduling."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rgd_visual.expression_packs import load_pack  # noqa: E402
from rgd_visual.preview_api import load_timeline, run_timeline  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path,
                        default=ROOT / "examples/expressions/expression-director.synthetic.json")
    parser.add_argument("--pack", type=Path, default=ROOT / "packs/eyes/core-v0.1.json")
    parser.add_argument("--frame-index", type=int, help="Export only the selected nested composer result (zero-based)")
    args = parser.parse_args()
    try:
        frames = load_timeline(args.input)
        output = run_timeline(load_pack(args.pack), frames, frame_index=args.frame_index)
    except (OSError, ValueError, TypeError, KeyError, RecursionError, IndexError):
        print("Invalid synthetic timeline; no output emitted", file=sys.stderr)
        raise SystemExit(2)
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
