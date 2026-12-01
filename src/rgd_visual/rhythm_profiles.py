"""Bounded experimental presentation profiles. No source/actuation authority.

All settings are exact integers or a boolean. Profiles are immutable for an
entire synthetic session; changing settings requires a new replay.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from types import MappingProxyType

PROFILE_SCHEMA = "openrgd.visual.rhythm-profile.v0.1-candidate"
BOUNDS = MappingProxyType({
    "geometry_ms": (160, 360),
    "gaze_ms": (80, 180),
    "active_gaze_ms": (60, 120),
    "blink_interval_pct": (75, 150),
    "blink_duration_pct": (80, 120),
    "micro_duration_ms": (160, 400),
    "micro_intensity_pct": (0, 150),
    "breath_period_pct": (75, 150),
    "breath_intensity_pct": (0, 150),
})


@dataclass(frozen=True)
class Parameters:
    geometry_ms: int = 240
    gaze_ms: int = 120
    active_gaze_ms: int = 80
    blink_interval_pct: int = 100
    blink_duration_pct: int = 100
    micro_duration_ms: int = 280
    micro_intensity_pct: int = 100
    breath_period_pct: int = 100
    breath_intensity_pct: int = 100
    contextual_blink: bool = True

    def __post_init__(self):
        for key, (lo, hi) in BOUNDS.items():
            value = getattr(self, key)
            if type(value) is not int or not lo <= value <= hi:
                raise ValueError("Invalid rhythm parameter: " + key)
        if type(self.contextual_blink) is not bool:
            raise ValueError("Invalid contextual_blink")
        if self.active_gaze_ms > self.gaze_ms:
            raise ValueError("Active gaze duration exceeds standard gaze")


PRESETS = MappingProxyType({
    "minimal": Parameters(300, 160, 120, 150, 100, 280, 0, 125, 0, False),
    "natural": Parameters(240, 120, 80, 100, 100, 280, 100, 100, 100, True),
    "attentive": Parameters(200, 100, 60, 90, 90, 240, 75, 100, 50, True),
    "expressive": Parameters(320, 140, 100, 80, 110, 360, 150, 85, 150, True),
})


@dataclass(frozen=True)
class RhythmProfile:
    profile_id: str
    parameters: Parameters

    def __post_init__(self):
        if type(self.profile_id) is not str or self.profile_id not in (*PRESETS, "custom"):
            raise ValueError("Invalid rhythm profile ID")
        if type(self.parameters) is not Parameters:
            raise ValueError("Invalid rhythm parameters")
        if self.profile_id in PRESETS and self.parameters != PRESETS[self.profile_id]:
            raise ValueError("Named preset parameters must match owner preset")

    def record(self):
        return {"schema_version": PROFILE_SCHEMA, "profile_id": self.profile_id,
                "parameters": asdict(self.parameters), "preview_only": True,
                "non_actuating": True, "grants_authority": False}

    def digest(self):
        raw = json.dumps(self.record(), sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
        return "sha256:" + sha256(raw).hexdigest()


def preset(name):
    if type(name) is not str or name not in PRESETS:
        raise ValueError("Unknown rhythm preset")
    return RhythmProfile(name, PRESETS[name])


def parse_profile(raw):
    keys = {"schema_version", "profile_id", "parameters", "preview_only", "non_actuating", "grants_authority"}
    if (type(raw) is not dict or set(raw) != keys or raw["schema_version"] != PROFILE_SCHEMA
            or raw["preview_only"] is not True or raw["non_actuating"] is not True
            or raw["grants_authority"] is not False):
        raise ValueError("Invalid synthetic rhythm profile")
    p = raw["parameters"]
    if type(p) is not dict or set(p) != {*BOUNDS, "contextual_blink"}:
        raise ValueError("Invalid parameter set")
    return RhythmProfile(raw["profile_id"], Parameters(**p))


def scaled(value, percent, lo, hi):
    """Integer nearest (ties up), bounded to established recipe limits."""
    return min(hi, max(lo, (value * percent + 50) // 100))
