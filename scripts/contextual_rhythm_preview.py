#!/usr/bin/env python3
"""Compare finite periodic and contextual synthetic sampling, no live renderer."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rgd_visual.contextual_rhythm import ContextualRhythm
from rgd_visual.expressive_continuity import ExpressiveContinuity
from rgd_visual.expression_packs import load_pack
from rgd_visual.preview_json import load_preview_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path,
                        default=ROOT / "examples/expressions/contextual-rhythm.synthetic.json")
    parser.add_argument("--policy", choices=("periodic", "contextual", "compare"), default="contextual")
    parser.add_argument("--sample-index", type=int)
    args = parser.parse_args()
    try:
        ticks = load_preview_json(args.input, limit=256 * 1024)
        if type(ticks) is not list or not 1 <= len(ticks) <= 128:
            raise ValueError("Expected 1..128 synthetic ticks")
        first = ticks[0]
        scope = {k: first[k] for k in ("robot_id", "session_id", "producer_session_id")}
        pack = load_pack(ROOT / "packs/eyes/core-v0.1.json")

        def run(cls):
            engine = cls(pack, **scope)
            rows = [engine.tick(tick) for tick in ticks]
            if args.sample_index is not None:
                if not 0 <= args.sample_index < len(rows):
                    raise ValueError("Sample index out of range")
                return rows[args.sample_index]
            return rows

        if args.policy == "compare":
            output = {"periodic": run(ExpressiveContinuity), "contextual": run(ContextualRhythm)}
        else:
            output = run(ContextualRhythm if args.policy == "contextual" else ExpressiveContinuity)
        rendered = json.dumps(output, ensure_ascii=False, allow_nan=False, indent=2)
    except (OSError, ValueError, TypeError, KeyError, RecursionError, IndexError):
        print("Invalid synthetic rhythm timeline; no output emitted", file=sys.stderr)
        raise SystemExit(2)
    print(rendered)


if __name__ == "__main__":
    main()
