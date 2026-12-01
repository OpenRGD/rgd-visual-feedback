#!/usr/bin/env python3
"""Replay an explicitly selected owner rhythm profile; no live settings."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rgd_visual.contextual_rhythm import ProfiledRhythm
from rgd_visual.rhythm_profiles import PRESETS, parse_profile, preset
from rgd_visual.expression_packs import load_pack
from rgd_visual.preview_json import load_preview_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--preset", choices=tuple(PRESETS))
    source.add_argument("--profile", type=Path)
    parser.add_argument("--describe", action="store_true", help="Export exact profile without replay")
    parser.add_argument("--input", type=Path, default=ROOT / "examples/expressions/contextual-rhythm.synthetic.json")
    args = parser.parse_args()
    try:
        profile = parse_profile(load_preview_json(args.profile, limit=8192)) if args.profile else preset(args.preset or "natural")
        if args.describe:
            output = profile.record()
        else:
            frames = load_preview_json(args.input, limit=256*1024)
            if type(frames) is not list or not 1 <= len(frames) <= 128:
                raise ValueError("Expected 1..128 synthetic ticks")
            scope = {k: frames[0][k] for k in ("robot_id", "session_id", "producer_session_id")}
            runtime = ProfiledRhythm(load_pack(ROOT / "packs/eyes/core-v0.1.json"), profile=profile, **scope)
            output = [runtime.tick(frame) for frame in frames]
        raw = json.dumps(output, ensure_ascii=False, allow_nan=False, indent=2)
    except (OSError, ValueError, TypeError, KeyError, RecursionError, IndexError):
        print("Invalid synthetic rhythm profile or timeline; no output emitted", file=sys.stderr)
        raise SystemExit(2)
    print(raw)


if __name__ == "__main__":
    main()
