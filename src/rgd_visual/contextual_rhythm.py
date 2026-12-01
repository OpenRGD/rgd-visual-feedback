"""VISUAL-0.3C.4B — deterministic contextual rhythm research.

Opt-in synthetic policy using the shared continuity pipeline. No audio,
attention/emotion inference, physical respiration, scheduler or device I/O.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass

from .expressive_continuity import (
    AnimationSample, ExpressiveContinuity, GAZE_MS, SAMPLE_MS, SIDES,
    apply_blink, blink_sample, pulse_sample, smoothstep,
)
from .expression_director import MAX_TIME
from .rhythm_profiles import Parameters, RhythmProfile, parse_profile, scaled

RESULT_SCHEMA = "openrgd.visual.contextual-rhythm-result.v0.1-candidate"
BLINK_OFFSET_MS = 80
BLINK_REFRACTORY_MS = 1000
MICRO_OFFSET_MS = 60
MICRO_DURATION_MS = 280
FAST_GAZE_MS = 80
GAZE_SHIFT_THRESHOLD = 0.18
BREATH_PERIOD = {"idle": 4800, "speaking": 3600}
BREATH_OPENNESS = 0.018
BREATH_PUPIL = 0.02
MICRO_OPENNESS = 0.025
MICRO_PUPIL = 0.02
MICRO_BROW = 1.0

# Local experimental presentation cues only. A capture-ended transition maps
# to connecting in C.1, so it is deliberately NOT a blink trigger.
BLINK_CUES = {"transcription.started": "transcribing", "playback.ended": "idle"}
MICRO_CUES = {"turn.started": "awaiting_user", "inference.started": "thinking"}


@dataclass(frozen=True)
class Clip:
    cue: str
    event_sequence: int
    observed: int
    start: int
    end: int

    def status(self, now):
        if now < self.start:
            return "pending"
        return "active" if now < self.end else "none"

    def report(self, now):
        return {"cue": self.cue, "event_sequence": self.event_sequence,
                "observed_monotonic_ms": self.observed, "start_monotonic_ms": self.start,
                "end_monotonic_ms": self.end, "status": self.status(now)}


@dataclass(frozen=True)
class RhythmState:
    key: tuple | None = None
    epoch: int | None = None
    blink: Clip | None = None
    micro: Clip | None = None
    last_blink_start: int | None = None
    breath_epoch: int | None = None


def bounded(value, lo, hi):
    return min(hi, max(lo, value))


def last_periodic_start(epoch, now, interval, duration):
    first = epoch + interval
    if now < first:
        return None
    period = interval + duration
    return first + ((now - first) // period) * period


def clip_from(event, delay, duration, now):
    start = event["observed_monotonic_ms"] + delay
    end = start + duration
    # Never backdate a new animation or start it at receipt time.
    if now > start or end > MAX_TIME:
        return None
    return Clip(event["kind"], event["sequence"], event["observed_monotonic_ms"], start, end)


def breath_wave(epoch, now, period):
    # Smooth bounded, deterministic rise/fall; no human respiration claim.
    u = ((now - epoch) % period) / period
    return smoothstep(2*u if u <= 0.5 else 2*(1-u))


class ContextualRhythm(ExpressiveContinuity):
    """One selected policy, not a second renderer or a live scheduler."""

    _result_schema = RESULT_SCHEMA
    _parameters = Parameters()

    def _geometry_duration(self):
        return self._parameters.geometry_ms

    def _gaze_duration(self, comp, now, target):
        if self._gaze is None or comp["gaze_status"] != "applied_in_preview":
            return self._parameters.gaze_ms
        current = self._gaze.sample(now)
        change = max(abs(target[side][axis] - current[side][axis])
                     for side in SIDES for axis in ("gaze_x", "gaze_y"))
        # No direction synthesis, evidence restamp, deadband or delayed hold.
        # Large fresh shifts in active interaction use the shorter candidate.
        if comp["functional_scene"] in ("awaiting_user", "listening", "speaking") and change >= GAZE_SHIFT_THRESHOLD:
            return self._parameters.active_gaze_ms
        return self._parameters.gaze_ms

    def _sample_animation(self, frame, result, comp, base_eyes, blocked, gesture_end,
                          gaze, gaze_state):
        prior = self._animation_state or RhythmState()
        now = result["now_monotonic_ms"]
        phase = comp["functional_scene"]
        timing = comp["expression"]["animation"]
        p = self._parameters
        interval = scaled(timing["blink_interval_ms"], p.blink_interval_pct, 2500, 12000)
        duration = scaled(timing["blink_duration_ms"], p.blink_duration_pct, 80, 250)
        event = frame["event"] if result["event_decision"] == "accepted" else None
        kind = event["kind"] if event is not None else None
        is_cue = kind in BLINK_CUES or kind in MICRO_CUES
        gaze_duration = gaze.end - gaze.start if now < gaze.end else 0
        detail = {
            "policy": "contextual_v0.1", "cue_decision": "not_requested",
            "suppression_reason": None, "blink_kind": "none",
            "blink_clip": None, "micro_clip": None, "micro_fraction": 0.0,
            "breath_active": False, "breath_fraction": 0.0, "breath_period_ms": 0,
            "gaze_track_duration_ms": gaze_duration,
        }
        # Explicit gestures take precedence over all additional decoration.
        reason = ("functional_cut" if blocked else
                  "gesture_geometry_cut" if gesture_end else
                  "social_overlay" if comp["social_overlay"] is not None else None)
        if reason is not None:
            detail["suppression_reason"] = reason
            detail["cue_decision"] = "suppressed" if is_cue else "not_requested"
            return AnimationSample(deepcopy(base_eyes), False, 0.0, (),
                                   RhythmState(last_blink_start=prior.last_blink_start), detail)

        key = (phase, interval, duration)
        if key == prior.key:
            epoch, blink, micro, breath_epoch = prior.epoch, prior.blink, prior.micro, prior.breath_epoch
        else:
            # Functional phase changes interrupt pending/active ornaments.
            epoch, blink, micro, breath_epoch = now, None, None, None
        last = prior.last_blink_start
        if blink is not None and now >= blink.end:
            blink = None
        if micro is not None and now >= micro.end:
            micro = None

        # A single periodic anchor and one bounded contextual slot, never a queue.
        periodic_start = last_periodic_start(epoch, now, interval, duration)
        if periodic_start is not None:
            last = periodic_start if last is None else max(last, periodic_start)
        periodic_active, periodic_fraction, periodic_due = blink_sample(epoch, now, interval, duration)

        if is_cue:
            expected = BLINK_CUES.get(kind, MICRO_CUES.get(kind))
            if (phase != expected or (kind in BLINK_CUES and not p.contextual_blink)
                    or (kind in MICRO_CUES and p.micro_intensity_pct == 0)):
                detail["cue_decision"] = "suppressed"
            elif kind in BLINK_CUES:
                candidate = clip_from(event, BLINK_OFFSET_MS, duration, now)
                if candidate is None:
                    detail["cue_decision"] = "missed_window"
                elif blink is not None or micro is not None or periodic_active:
                    detail["cue_decision"] = "busy"
                elif last is not None and candidate.start - last < BLINK_REFRACTORY_MS:
                    detail["cue_decision"] = "refractory"
                else:
                    blink = candidate
                    # Reserve spacing even if a future tick misses/cancels it.
                    last = candidate.start
                    epoch = candidate.end
                    periodic_active, periodic_fraction, periodic_due = blink_sample(epoch, now, interval, duration)
                    detail["cue_decision"] = "blink_scheduled"
            else:
                candidate = clip_from(event, MICRO_OFFSET_MS, p.micro_duration_ms, now)
                if candidate is None:
                    detail["cue_decision"] = "missed_window"
                elif micro is not None or blink is not None or periodic_active:
                    detail["cue_decision"] = "busy"
                else:
                    micro = candidate
                    detail["cue_decision"] = "micro_scheduled"

        deadlines = []
        active, fraction = False, 0.0
        if blink is not None:
            detail["blink_clip"] = blink.report(now)
            active = blink.status(now) == "active"
            fraction, due = pulse_sample(blink.start, now, blink.end - blink.start)
            deadlines.append(due)
            if active:
                detail["blink_kind"] = "contextual"
        elif micro is None:
            # The periodic cadence is also subject to the refractory guard.
            # No catch-up when a sample misses a whole interval.
            if periodic_active:
                active, fraction = True, periodic_fraction
                detail["blink_kind"] = "spontaneous"
            deadlines.append(periodic_due)

        sampled = deepcopy(base_eyes)
        if micro is not None:
            detail["micro_clip"] = micro.report(now)
            pulse, due = pulse_sample(micro.start, now, micro.end - micro.start)
            detail["micro_fraction"] = pulse
            deadlines.append(due)
            for side in SIDES:
                eye = sampled[side]
                eye["openness"] = bounded(eye["openness"] + MICRO_OPENNESS*(p.micro_intensity_pct/100)*pulse, 0.12, 1)
                eye["pupil_scale"] = bounded(eye["pupil_scale"] + MICRO_PUPIL*(p.micro_intensity_pct/100)*pulse, 0.6, 1.4)
                # Symmetric tiny brow lift; not an emotion or mental-state claim.
                sign = -1 if side == "left" else 1
                eye["brow_tilt_deg"] = bounded(eye["brow_tilt_deg"] + sign*MICRO_BROW*(p.micro_intensity_pct/100)*pulse, -20, 20)

        period = BREATH_PERIOD.get(phase) if timing["mode"] == "breathe" else None
        if period is not None and p.breath_intensity_pct > 0 and blink is None and micro is None and not active:
            period = scaled(period, p.breath_period_pct, 2700, 7200)
            if breath_epoch is None:
                breath_epoch = now
            wave = breath_wave(breath_epoch, now, period)
            detail.update(breath_active=True, breath_fraction=wave, breath_period_ms=period)
            for side in SIDES:
                eye = sampled[side]
                eye["openness"] = bounded(eye["openness"] + BREATH_OPENNESS*(p.breath_intensity_pct/100)*wave, 0.12, 1)
                eye["pupil_scale"] = bounded(eye["pupil_scale"] + BREATH_PUPIL*(p.breath_intensity_pct/100)*wave, 0.6, 1.4)
            # Sample only current phase; no independent wall clock.
            next_edge = now + (period//2 - ((now-breath_epoch) % (period//2)))
            deadlines.append(min(now + SAMPLE_MS, next_edge))
        else:
            breath_epoch = None

        sampled = apply_blink(sampled, fraction)
        state = RhythmState(key, epoch, blink, micro, last, breath_epoch)
        return AnimationSample(sampled, active, fraction, tuple(deadlines), state, detail)


class ProfiledRhythm(ContextualRhythm):
    """Explicit owner profile; the original C.4B default result remains stable."""

    _result_schema = "openrgd.visual.profiled-rhythm-result.v0.1-candidate"

    def __init__(self, pack, *, robot_id, session_id, producer_session_id, profile):
        if type(profile) is not RhythmProfile:
            raise ValueError("Explicit validated RhythmProfile required")
        self._profile = parse_profile(profile.record())
        self._parameters = self._profile.parameters
        super().__init__(pack, robot_id=robot_id, session_id=session_id,
                         producer_session_id=producer_session_id)

    def tick(self, frame):
        result = super().tick(frame)
        result["profile"] = self._profile.record()
        result["profile_digest"] = self._profile.digest()
        return result
