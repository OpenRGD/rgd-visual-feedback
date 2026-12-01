"""VISUAL-0.3C.1: finite, deterministic synthetic event-to-Director runtime.

No actual Voice input, device, timer, service, authority, transport or clock
lookup. One explicitly bound synthetic producer session; serialized caller.
"""
from __future__ import annotations

from copy import deepcopy
import re
from typing import Any

from .expression_director import ExpressionDirector, STEP_SCHEMA, MAX_TIME
from .eye_composition import SCHEMA as COMPOSE_SCHEMA, VOICE_STALE_MS, GAZE_STALE_MS

TICK_SCHEMA = "openrgd.visual.director-runtime-tick.v0.1-candidate"
RESULT_SCHEMA = "openrgd.visual.director-runtime-result.v0.1-candidate"
SOURCE = "operator_synthetic_preview"
MAX_TURNS = 256
_ID = re.compile(r"[a-f0-9]{32}")
_TICK = {"schema_version", "source_kind", "robot_id", "session_id",
         "producer_session_id", "sequence", "now_monotonic_ms",
         "transport_available", "event", "display", "gaze", "gesture_request"}
_EVENT = {"kind", "sequence", "turn_id", "observed_monotonic_ms",
          "stage", "capture_confirmed", "playback_confirmed"}
PHASE = {
    "initial": "connecting",
    "ready": "idle",
    "waiting_capture": "awaiting_user",
    "capturing": "listening",
    "captured": "connecting",
    "transcribing": "transcribing",
    "thinking": "thinking",
    "playing": "speaking",
    "played": "idle",
    "fault": "error"
}
_TRANSITIONS = {
    "capture.started": (("waiting_capture",), "capturing"),
    "capture.ended": (("capturing",), "captured"),
    "transcription.started": (("captured",), "transcribing"),
    "inference.started": (("captured", "transcribing"), "thinking"),
    "playback.started": (("thinking",), "playing"),
    "playback.ended": (("playing",), "played"),
    "turn.completed": (("played",), "ready"),
}
_EVENTS = frozenset((*_TRANSITIONS, "voice.ready", "turn.started",
                     "turn.cancelled", "voice.error", "heartbeat"))


def need(ok, code):
    if not ok:
        raise ValueError(code)


def integer(value, label):
    need(type(value) is int and 0 <= value <= MAX_TIME, "INVALID_" + label)
    return value


def identifier(value, label):
    need(type(value) is str and _ID.fullmatch(value), "INVALID_" + label)
    return value


def exact(value, fields, label):
    need(type(value) is dict and set(value) == fields, "INVALID_" + label)


class DirectorRuntime:
    """One finite synthetic lab session, not a live runtime or wire consumer.

    Every tick (including no-event watchdog ticks) composes with the existing
    Director. Voice's event clock is deliberately the same simulated clock as
    the caller's. New event timestamps are never inferred from receipt time.
    No automatic session rollover, replay recovery or timer execution.
    """

    def __init__(self, pack, *, robot_id, session_id, producer_session_id):
        self._director = ExpressionDirector(pack, robot_id=robot_id, session_id=session_id)
        self._robot_id = robot_id
        self._session_id = session_id
        self._producer = identifier(producer_session_id, "PRODUCER_SESSION")
        self._sequence = -1
        self._now = None
        self._voice_seq = -1
        self._voice_time = None
        self._stage = "initial"
        self._turn = None
        self._seen_turns = set()
        self._suspension = None

    def _transition(self, event, stage, turn, seen):
        kind, eid = event["kind"], event["turn_id"]
        if kind == "voice.ready":
            need(stage in ("initial", "ready", "fault") and turn is None and eid is None,
                 "READY_REQUIRES_NO_ACTIVE_TURN")
            stage = "ready"
        elif kind == "turn.started":
            need(stage == "ready" and turn is None and eid is not None, "TURN_START_NOT_READY")
            need(eid not in seen, "TURN_ID_REPLAY")
            need(len(seen) < MAX_TURNS, "TURN_CAPACITY_REACHED")
            seen.add(eid)
            turn, stage = eid, "waiting_capture"
        elif kind == "voice.error":
            need(eid == turn, "WRONG_TURN")
            turn, stage = None, "fault"
        elif kind == "heartbeat":
            need(stage != "initial" and eid == turn, "HEARTBEAT_WRONG_SCOPE")
        elif kind == "turn.cancelled":
            need(turn is not None and eid == turn, "WRONG_TURN")
            turn, stage = None, "ready"
        else:
            need(turn is not None and eid == turn, "WRONG_TURN")
            allowed, next_stage = _TRANSITIONS[kind]
            need(stage in allowed, "INVALID_VOICE_TRANSITION")
            stage = next_stage
            if kind == "turn.completed":
                turn = None
        # The producer fixture must explicitly confirm the new stage and
        # evidence, including heartbeat. No synthesized capture/playback truth.
        need(event["stage"] == stage, "VOICE_STAGE_MISMATCH")
        need(event["capture_confirmed"] == (stage == "capturing"),
             "CAPTURE_CONFIRMATION_MISMATCH")
        need(event["playback_confirmed"] == (stage == "playing"),
             "PLAYBACK_CONFIRMATION_MISMATCH")
        return stage, turn

    def tick(self, frame: Any):
        exact(frame, _TICK, "RUNTIME_TICK")
        need(frame["schema_version"] == TICK_SCHEMA and frame["source_kind"] == SOURCE,
             "SYNTHETIC_TICKS_ONLY")
        need(frame["robot_id"] == self._robot_id and frame["session_id"] == self._session_id
             and frame["producer_session_id"] == self._producer, "WRONG_RUNTIME_SCOPE")
        seq = integer(frame["sequence"], "TICK_SEQUENCE")
        now = integer(frame["now_monotonic_ms"], "TICK_TIME")
        need(seq == self._sequence + 1, "TICK_SEQUENCE_NOT_CONTIGUOUS")
        need(self._now is None or now >= self._now, "TICK_CLOCK_REGRESSED")
        available = frame["transport_available"]
        need(type(available) is bool, "INVALID_TRANSPORT_FLAG")
        event = deepcopy(frame["event"])
        if event is not None:
            exact(event, _EVENT, "VOICE_EVENT")
            need(available, "EVENT_WITH_TRANSPORT_LOST")
            need(type(event["kind"]) is str and event["kind"] in _EVENTS, "UNKNOWN_VOICE_EVENT")
            integer(event["sequence"], "VOICE_SEQUENCE")
            t = integer(event["observed_monotonic_ms"], "VOICE_TIME")
            need(t <= now, "VOICE_EVENT_FROM_FUTURE")
            if event["turn_id"] is not None:
                identifier(event["turn_id"], "TURN_ID")
            need(type(event["stage"]) is str and event["stage"] in PHASE, "UNKNOWN_VOICE_STAGE")
            need(type(event["capture_confirmed"]) is bool and type(event["playback_confirmed"]) is bool,
                 "INVALID_VOICE_CONFIRMATION")

        # Stage all state until the existing Director validates and composes.
        stage, turn = self._stage, self._turn
        seen = set(self._seen_turns)
        voice_seq, voice_time = self._voice_seq, self._voice_time
        suspension = self._suspension
        if suspension is None:
            if not available:
                suspension = "transport_lost"
            elif voice_time is not None and now - voice_time > VOICE_STALE_MS:
                # A new event cannot conceal an unobserved watchdog expiry.
                suspension = "voice_watchdog_expired"
            elif event is not None:
                need(event["sequence"] > voice_seq, "VOICE_SEQUENCE_REPLAY")
                need(voice_time is None or event["observed_monotonic_ms"] > voice_time,
                     "VOICE_TIMESTAMP_NOT_ADVANCED")
                if event["sequence"] != voice_seq + 1:
                    suspension = "voice_sequence_gap"
                elif now - event["observed_monotonic_ms"] > VOICE_STALE_MS:
                    suspension = "voice_event_stale"
        decision = "no_event"
        if event is not None:
            if suspension is not None:
                decision = "blocked_resync"
            else:
                stage, turn = self._transition(event, stage, turn, seen)
                voice_seq, voice_time = event["sequence"], event["observed_monotonic_ms"]
                decision = "accepted"

        # No sample when transport continuity is lost. No timestamp restamp,
        # no fabricated monitoring/disabled mic and no implicit restart.
        voice = mic = None
        if suspension is None and voice_time is not None:
            voice = {"phase": PHASE[stage], "observed_monotonic_ms": voice_time,
                     "capture_confirmed": stage == "capturing",
                     "playback_confirmed": stage == "playing"}
            mic = {"state": "capturing" if stage == "capturing" else "unknown",
                   "observed_monotonic_ms": voice_time}
        result = self._director.step({
            "schema_version": STEP_SCHEMA, "session_id": self._session_id, "sequence": seq,
            "composition": {"schema_version": COMPOSE_SCHEMA, "source_kind": SOURCE,
                            "robot_id": self._robot_id, "now_monotonic_ms": now,
                            "voice": voice, "microphone": mic, "display": frame["display"],
                            "gaze": frame["gaze"], "gesture": None},
            "gesture_request": frame["gesture_request"],
        })
        # After the Director succeeds, only fixed validated values are used.
        deadlines = []
        if voice is not None:
            deadlines.append(voice_time + VOICE_STALE_MS + 1)
        if frame["gaze"] is not None:
            deadlines.append(frame["gaze"]["observed_monotonic_ms"] + GAZE_STALE_MS + 1)
        overlay = result["composition"]["social_overlay"]
        if overlay is not None:
            deadlines.append(now + overlay["remaining_ms"])
        due = min((d for d in deadlines if now < d <= MAX_TIME), default=None)
        self._sequence, self._now = seq, now
        self._voice_seq, self._voice_time = voice_seq, voice_time
        self._stage, self._turn, self._seen_turns = stage, turn, seen
        self._suspension = suspension
        return {
            "schema_version": RESULT_SCHEMA, "source_kind": SOURCE,
            "robot_id": self._robot_id, "session_id": self._session_id,
            "producer_session_id": self._producer, "sequence": seq, "now_monotonic_ms": now,
            "event_decision": decision, "last_accepted_stage": stage,
            "last_accepted_turn_id": turn, "seen_turn_count": len(seen),
            "last_voice_sequence": voice_seq if voice_seq >= 0 else None,
            "last_voice_observed_monotonic_ms": voice_time,
            "fault_latched": stage == "fault",
            "resync_required": suspension is not None, "suspension_reason": suspension,
            "next_tick_due_monotonic_ms": due, "director": result,
            "source_authenticated": False, "hardware_commands_sent": False,
            "physical_output_observed": False, "actuation_enabled": False,
            "preview_only": True, "non_actuating": True,
        }
