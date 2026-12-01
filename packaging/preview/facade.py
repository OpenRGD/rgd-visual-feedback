"""Registration-only candidate CLI facade; no automatic activation.

The historical loader is not restored in Core. attach(root) is a proposed
Typer-style registration adapter, not a claim of loader conformance.
"""
from __future__ import annotations

import argparse
from importlib.resources import files, as_file
import json
from pathlib import Path
import sys
from typing import Optional

from .expression_packs import load_pack
from .preview_api import load_timeline, run_timeline


def describe_command() -> None:
    manifest = json.loads(files(__package__).joinpath("module.openrgd.json").read_text(encoding="utf-8"))
    # A declaration only. Do not derive installed/health/authorization status.
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


def timeline_command(input_path: Path, frame_index: Optional[int] = None) -> None:
    try:
        pack_resource = files(__package__).joinpath("packs", "eyes", "core-v0.1.json")
        with as_file(pack_resource) as pack_path:
            result = run_timeline(load_pack(pack_path), load_timeline(input_path),
                                  frame_index=frame_index)
        output = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    except (OSError, ValueError, TypeError, KeyError, RecursionError, IndexError):
        print("Invalid synthetic timeline; no output emitted", file=sys.stderr)
        raise SystemExit(2)
    print(output)


def attach(registration_root):
    """Only register callables; do not invoke commands or read data at attach."""
    registration_root.command("describe")(describe_command)
    registration_root.command("timeline")(timeline_command)


def main():
    parser = argparse.ArgumentParser(description="Visual Feedback offline preview only")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("describe", help="Read the embedded candidate declaration")
    timeline = sub.add_parser("timeline", help="Evaluate explicit synthetic input JSON")
    timeline.add_argument("--input", type=Path, required=True)
    timeline.add_argument("--frame-index", type=int)
    args = parser.parse_args()
    if args.command == "describe":
        describe_command()
    else:
        timeline_command(args.input, args.frame_index)
