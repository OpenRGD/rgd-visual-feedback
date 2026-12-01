#!/usr/bin/env python3
"""Finite synthetic event timeline: no live service, scheduler or I/O adapter."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rgd_visual.director_runtime import DirectorRuntime
from rgd_visual.expression_packs import load_pack
from rgd_visual.preview_json import load_preview_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path,
                        default=ROOT / "examples/expressions/director-runtime.synthetic.json")
    parser.add_argument("--frame-index", type=int, help="Export existing Composer result")
    args = parser.parse_args()
    try:
        frames = load_preview_json(args.input, limit=256 * 1024)
        if type(frames) is not list or not 1 <= len(frames) <= 128:
            raise ValueError("Expected 1..128 synthetic ticks")
        first = frames[0]
        runtime = DirectorRuntime(load_pack(ROOT / "packs/eyes/core-v0.1.json"),
                                  robot_id=first["robot_id"], session_id=first["session_id"],
                                  producer_session_id=first["producer_session_id"])
        output = [runtime.tick(frame) for frame in frames]
        if args.frame_index is not None:
            if not 0 <= args.frame_index < len(output):
                raise ValueError("Frame index out of range")
            output = output[args.frame_index]["director"]["composition"]
        print(json.dumps(output, ensure_ascii=False, allow_nan=False, indent=2))
    except (OSError, ValueError, TypeError, KeyError, RecursionError, IndexError):
        print("Invalid synthetic runtime timeline; no output emitted", file=sys.stderr)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
