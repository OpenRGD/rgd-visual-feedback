"""Bounded UTF-8 JSON for synthetic checkout-only preview commands.

This is not a live transport or an authorization check. Paths are supplied by
a local operator in a trusted review checkout. No schema or policy here.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def unique_object(pairs: list[tuple[str, Any]]) -> dict:
    result: dict = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def _reject_constant(_value: str) -> None:
    raise ValueError("Non-finite JSON constant")


def load_preview_json(path: Path, *, limit: int) -> Any:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Preview must be a regular file")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if not 0 < len(raw) <= limit:
        raise ValueError("Empty or oversized preview")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                      parse_constant=_reject_constant)
