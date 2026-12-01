"""Finite expressive continuity research above the existing synthetic Director.

The original runtime result is kept unchanged. Only sampled eye geometry
is derived, never a new Voice/RI observation, physical frame, or device effect.
No timers, random state, real clock, live ingress, renderer or device I/O.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass

from .director_runtime import DirectorRuntime
from .expression_director import MAX_TIME
from .expressions import plan_eye_preview

RESULT_SCHEMA = "openrgd.visual.expressive-continuity-result.v0.1-candidate"
GEOMETRY_MS = 240
GAZE_MS = 120
SAMPLE_MS = 20
MIN_OPENNESS = 0.12
SIDES = ("left", "right")
SHAPE = ("openness", "pupil_scale", "brow_tilt_deg")
GAZE = ("gaze_x", "gaze_y")
# This is a conservative presentation-only bypass, not a phase classifier.
# Director/Composer remain the only policy owners of the target.
CUT_SCENES = frozenset(("error", "off", "boot", "connecting", "link_lost", "rest"))


def smoothstep(t):
    return t * t * (3.0 - 2.0 * t)


def select(eyes, fields):
    return {side: {k: eyes[side][k] for k in fields} for side in SIDES}


@dataclass(frozen=True)
class Track:
    origin: dict
    target: dict
    start: int
    end: int

    def sample(self, now):
        if now >= self.end:
            return deepcopy(self.target)
        if now <= self.start:
            return deepcopy(self.origin)
        w = smoothstep((now - self.start) / (self.end - self.start))
        output = {}
        for side in SIDES:
            output[side] = {}
            for key, a in self.origin[side].items():
                b = self.target[side][key]
                # Clamp to the segment endpoints, including floating roundoff.
                output[side][key] = min(max(a + (b - a) * w, min(a, b)), max(a, b))
        return output


def advance(track, target, now, duration, *, cut):
    if cut or track is None or now == MAX_TIME:
        return Track(deepcopy(target), deepcopy(target), now, now), "snapped"
    if track.target == target:
        return track, "interpolating" if now < track.end else "settled"
    start = track.sample(now)
    if start == target:
        return Track(start, deepcopy(target), now, now), "settled"
    end = min(MAX_TIME, now + duration)
    return (Track(start, deepcopy(target), now, end),
            "retargeted" if now < track.end else "started")


def hard_cut(result, composition):
    if result["resync_required"] or not composition["voice_sample_current"]:
        return "source_unavailable"
    if result["fault_latched"] or composition["functional_scene"] == "error":
        return "fault"
    if composition["eyes_disabled"]:
        return "eyes_disabled"
    if composition["display_link_state"] != "ready":
        return "display_unavailable"
    if ("reduced_motion" in composition["reasons"]):
        return "reduced_motion"
    if (composition["functional_scene"] in CUT_SCENES or
            composition["eyes_scene"] in CUT_SCENES):
        return "critical_scene"
    return None


def blink_sample(epoch, now, interval, duration):
    """Deterministic recipe-derived eyelid research; no queue of missed blinks.

    A cycle is open interval then blink duration, matching the existing
    authoring preview cadence. Close in 40%, reopen in 60%; not biometrics.
    """
    first = epoch + interval
    if now < first:
        return False, 0.0, first
    period = interval + duration
    start = first + ((now - first) // period) * period
    elapsed = now - start
    if elapsed >= duration:
        return False, 0.0, start + period
    fraction, next_due = pulse_sample(start, now, duration)
    return True, fraction, next_due


def pulse_sample(start, now, duration):
    """Sample a single bounded 40/60 smooth pulse and its next boundary."""
    elapsed = now - start
    if elapsed < 0:
        return 0.0, start
    if elapsed >= duration:
        return 0.0, None
    close = max(1, duration * 2 // 5)
    if elapsed <= close:
        fraction = smoothstep(elapsed / close)
        next_due = min(now + SAMPLE_MS, start + close) if elapsed < close else min(now + SAMPLE_MS, start + duration)
    else:
        fraction = 1.0 - smoothstep((elapsed - close) / (duration - close))
        next_due = min(now + SAMPLE_MS, start + duration)
    return fraction, next_due


def apply_blink(eyes, fraction):
    sampled = deepcopy(eyes)
    for side in SIDES:
        a = sampled[side]["openness"]
        sampled[side]["openness"] = max(MIN_OPENNESS, min(a, a + (MIN_OPENNESS - a) * fraction))
    return sampled


@dataclass(frozen=True)
class AnimationSample:
    eyes: dict
    blink_active: bool
    blink_fraction: float
    deadlines: tuple
    state: object
    detail: dict | None = None


class ExpressiveContinuity:
    """One finite synthetic lab session. Feed exact existing C.1 ticks.

    Staged owner runtime and bounded tracks commit only after a sampled
    frame is produced. Copy cost is acceptable for research, not a latency
    qualification. No externally supplied target/result is accepted.
    """

    def __init__(self, pack, *, robot_id, session_id, producer_session_id):
        self._runtime = DirectorRuntime(pack, robot_id=robot_id, session_id=session_id,
                                        producer_session_id=producer_session_id)
        self._shape = None
        self._gaze = None
        self._blocked = True
        self._animation_state = None

    def _geometry_duration(self):
        return GEOMETRY_MS

    def _gaze_duration(self, comp, now, target):
        return GAZE_MS

    def _sample_animation(self, frame, result, comp, base_eyes, blocked, gesture_end,
                          gaze, gaze_state):
        """Original C.4A periodic reference; one policy per sampled frame."""
        key, epoch = self._animation_state or (None, None)
        now = result["now_monotonic_ms"]
        animation = comp["expression"]["animation"]
        active, fraction, due = False, 0.0, None
        if blocked:
            key = epoch = None
        else:
            next_key = (comp["functional_scene"], animation["blink_interval_ms"], animation["blink_duration_ms"])
            if key != next_key:
                key, epoch = next_key, now
            active, fraction, due = blink_sample(
                epoch, now, animation["blink_interval_ms"], animation["blink_duration_ms"])
        return AnimationSample(apply_blink(base_eyes, fraction), active, fraction,
                               (due,), (key, epoch))

    _result_schema = RESULT_SCHEMA

    def tick(self, frame):
        # The owner runtime owns admission, timestamps and all gesture policy.
        staged = deepcopy(self._runtime)
        result = staged.tick(frame)
        comp = result["director"]["composition"]
        now = result["now_monotonic_ms"]
        target = comp["expression"]
        eyes = target["eyes"]
        cut_reason = hard_cut(result, comp)
        blocked = cut_reason is not None
        if not blocked and self._blocked:
            cut_reason = "initial_or_recovery"
        # Expired/interrupted incompatible gestures may not remain visible
        # through a shape tail. Compatible replacements can be retargeted.
        gesture_end = result["director"]["previous_gesture_transition"] in ("expired", "interrupted")
        shape_cut = cut_reason is not None or gesture_end
        gaze_cut = cut_reason is not None or comp["gaze_status"] != "applied_in_preview"
        shape, shape_state = advance(self._shape, select(eyes, SHAPE), now, self._geometry_duration(), cut=shape_cut)
        gaze_target = select(eyes, GAZE)
        gaze_duration = self._gaze_duration(comp, now, gaze_target)
        gaze, gaze_state = advance(self._gaze, gaze_target, now, gaze_duration, cut=gaze_cut)
        shape_values, gaze_values = shape.sample(now), gaze.sample(now)
        base_eyes = {side: {**shape_values[side], **gaze_values[side]} for side in SIDES}

        animation_sample = self._sample_animation(
            frame, result, comp, base_eyes, blocked, gesture_end, gaze, gaze_state)
        sampled = animation_sample.eyes
        # Reuse the canonical geometry-to-frame projection. Do not export
        # this as a forged Composer result or apply a second CSS animation.
        recipe = deepcopy(target)
        recipe["eyes"] = sampled
        recipe["animation"]["mode"] = "still"
        frames = plan_eye_preview(recipe)["eye_frames"]
        due = [result["next_tick_due_monotonic_ms"], *animation_sample.deadlines]
        for track in (shape, gaze):
            if now < track.end:
                due.append(min(now + SAMPLE_MS, track.end))
        deadline = min((d for d in due if d is not None and now < d <= MAX_TIME), default=None)

        out = {
            "schema_version": self._result_schema,
            "source_kind": "operator_synthetic_preview",
            "presentation_mode": "sampled_static_no_local_animation",
            "runtime": result,
            "base_eyes": base_eyes,
            "sampled_eyes": sampled,
            "sampled_eye_frames": frames,
            "geometry_transition": shape_state,
            "geometry_remaining_ms": max(0, shape.end - now),
            "gaze_transition": gaze_state,
            "gaze_remaining_ms": max(0, gaze.end - now),
            "hard_cut_reason": cut_reason,
            "gesture_geometry_cut": gesture_end,
            "blink_active": animation_sample.blink_active,
            "blink_fraction": animation_sample.blink_fraction,
            "next_sample_due_monotonic_ms": deadline,
            "source_authenticated": False,
            "hardware_commands_sent": False,
            "physical_output_observed": False,
            "actuation_enabled": False,
            "preview_only": True,
            "non_actuating": True,
        }
        if animation_sample.detail is not None:
            out["rhythm"] = animation_sample.detail
        self._runtime, self._shape, self._gaze = staged, shape, gaze
        self._blocked, self._animation_state = blocked, animation_sample.state
        return out
