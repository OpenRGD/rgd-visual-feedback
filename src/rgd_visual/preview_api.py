"""Finite synthetic preview API shared by checkout CLI and packaged facade.

No implicit device access, clock, scheduler or runtime authorization.
"""
from __future__ import annotations

from pathlib import Path

from .expression_director import ExpressionDirector
from .preview_json import load_preview_json

MAX_BYTES = 256 * 1024
MAX_STEPS = 128


def load_timeline(path: Path) -> list:
    frames = load_preview_json(path, limit=MAX_BYTES)
    if not isinstance(frames, list) or not 1 <= len(frames) <= MAX_STEPS:
        raise ValueError("Expected 1..128 synthetic steps")
    return frames


def run_timeline(pack: dict, frames: list, *, frame_index: int | None = None):
    """Evaluate one complete finite trace; use the existing Director unchanged."""
    if not isinstance(frames, list) or not 1 <= len(frames) <= MAX_STEPS:
        raise ValueError("Expected 1..128 synthetic steps")
    if frame_index is not None and (type(frame_index) is not int or
                                    not 0 <= frame_index < len(frames)):
        raise ValueError("Frame index out of range")
    first = frames[0]
    director = ExpressionDirector(pack, robot_id=first["composition"]["robot_id"],
                                  session_id=first["session_id"])
    results = [director.step(frame) for frame in frames]
    return results if frame_index is None else results[frame_index]["composition"]
