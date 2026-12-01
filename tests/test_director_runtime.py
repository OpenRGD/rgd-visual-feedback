"""Offline runtime policy, actual owner conformance and negative cases."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from rgd_visual.director_runtime import DirectorRuntime, TICK_SCHEMA, MAX_TURNS
from rgd_visual.expression_director import MAX_TIME
from rgd_visual.expression_packs import load_pack
from rgd_visual.eye_composition import VOICE_STALE_MS, GAZE_STALE_MS

ROOT = Path(__file__).resolve().parents[1]
A, B, C = "a" * 32, "b" * 32, "c" * 32
ROBOT = "demo-runtime"


def event(kind, seq, time, stage, turn=None):
    return {"kind": kind, "sequence": seq, "turn_id": turn,
            "observed_monotonic_ms": time, "stage": stage,
            "capture_confirmed": stage == "capturing", "playback_confirmed": stage == "playing"}


def tick(seq, now, evt=None, **extra):
    return {"schema_version": TICK_SCHEMA, "source_kind": "operator_synthetic_preview",
            "robot_id": ROBOT, "session_id": A, "producer_session_id": B,
            "sequence": seq, "now_monotonic_ms": now, "transport_available": True,
            "event": evt, "display": {"link_state": "ready", "eyes_enabled": True, "reduced_motion": False},
            "gaze": None, "gesture_request": None, **extra}


def composition(result):
    return result["director"]["composition"]


class RuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = load_pack(ROOT / "packs/eyes/core-v0.1.json")

    def runtime(self):
        return DirectorRuntime(self.pack, robot_id=ROBOT, session_id=A, producer_session_id=B)

    def ready(self):
        r = self.runtime()
        r.tick(tick(0, 0, event("voice.ready", 0, 0, "ready")))
        return r

    def capturing(self):
        r = self.ready()
        r.tick(tick(1, 10, event("turn.started", 1, 10, "waiting_capture", C)))
        r.tick(tick(2, 20, event("capture.started", 2, 20, "capturing", C)))
        return r

    def test_canonical_timeline_and_contracts(self):
        from jsonschema import Draft202012Validator
        from referencing import Registry, Resource
        schemas = [json.loads(p.read_bytes()) for p in (ROOT / "contracts").glob("*.schema.json")]
        registry = Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in schemas)
        validators = {s["$id"].rsplit("/", 1)[-1]: Draft202012Validator(s, registry=registry) for s in schemas}
        v1 = validators["director-runtime-tick.v0.1"]
        v2 = validators["director-runtime-result.v0.1"]
        frames = json.loads((ROOT / "examples/expressions/director-runtime.synthetic.json").read_bytes())
        r = self.runtime()
        results = []
        for f in frames:
            v1.validate(f)
            out = r.tick(f)
            v2.validate(out)
            results.append(out)
            self.assertFalse(out["hardware_commands_sent"])
            self.assertFalse(out["director"]["composition"]["ring_intent"]["applied"])
        self.assertEqual([composition(x)["functional_scene"] for x in results],
                         ["idle", "awaiting_user", "listening", "listening", "connecting",
                          "transcribing", "thinking", "thinking", "speaking", "speaking",
                          "idle", "idle", "error", "error", "idle", "idle", "connecting", "connecting"])
        self.assertEqual(results[1]["director"]["gesture_decision"], "admitted")
        self.assertEqual(results[2]["director"]["previous_gesture_transition"], "interrupted")
        self.assertTrue(results[12]["fault_latched"])
        self.assertFalse(results[14]["fault_latched"])
        self.assertEqual(results[16]["suspension_reason"], "voice_watchdog_expired")
        self.assertEqual(results[17]["event_decision"], "blocked_resync")
        self.assertEqual(results, [self.runtime().tick(frames[0])] + results[1:])
        fresh = self.runtime()
        self.assertEqual(results, [fresh.tick(f) for f in frames])
        for k in ("source_authenticated", "hardware_commands_sent", "physical_output_observed", "actuation_enabled"):
            self.assertFalse(v2.is_valid({**results[0], k: True}))
        self.assertFalse(v1.is_valid({**frames[0], "source_kind": "live"}))

    def test_capture_requires_confirmation_and_atomic_retry(self):
        r = self.ready()
        r.tick(tick(1, 10, event("turn.started", 1, 10, "waiting_capture", C)))
        wrong = event("capture.started", 2, 20, "capturing", C)
        wrong["capture_confirmed"] = False
        with self.assertRaisesRegex(ValueError, "CAPTURE_CONFIRMATION"):
            r.tick(tick(2, 20, wrong))
        out = r.tick(tick(2, 20, event("capture.started", 2, 20, "capturing", C)))
        self.assertEqual(composition(out)["functional_scene"], "listening")

    def test_heartbeat_cannot_change_stage_or_flags(self):
        r = self.capturing()
        with self.assertRaisesRegex(ValueError, "VOICE_STAGE_MISMATCH"):
            r.tick(tick(3, 30, event("heartbeat", 3, 30, "playing", C)))
        out = r.tick(tick(3, 30, event("heartbeat", 3, 30, "capturing", C)))
        self.assertEqual(out["last_voice_observed_monotonic_ms"], 30)

    def test_tick_does_not_refresh_and_exact_deadline(self):
        r = self.capturing()
        boundary = 20 + VOICE_STALE_MS
        out = r.tick(tick(3, boundary))
        self.assertEqual(out["last_voice_observed_monotonic_ms"], 20)
        self.assertEqual(out["next_tick_due_monotonic_ms"], boundary + 1)
        self.assertEqual(composition(out)["functional_scene"], "listening")
        out = r.tick(tick(4, boundary + 1))
        self.assertTrue(out["resync_required"])
        self.assertEqual(composition(out)["functional_scene"], "connecting")
        self.assertEqual(composition(out)["ring_intent"]["brightness"], 0)

    def test_event_cannot_hide_missed_watchdog(self):
        r = self.capturing()
        now = 21 + VOICE_STALE_MS
        out = r.tick(tick(3, now, event("heartbeat", 3, now, "capturing", C)))
        self.assertEqual(out["event_decision"], "blocked_resync")
        self.assertEqual(out["last_voice_sequence"], 2)
        self.assertTrue(out["resync_required"])
        self.assertEqual(composition(out)["functional_scene"], "connecting")

    def test_original_event_time_not_receipt(self):
        r = self.ready()
        out = r.tick(tick(1, 500, event("turn.started", 1, 100, "waiting_capture", C)))
        self.assertEqual(out["last_voice_observed_monotonic_ms"], 100)
        self.assertEqual(out["next_tick_due_monotonic_ms"], 100 + VOICE_STALE_MS + 1)

    def test_first_stale_event_suspends(self):
        r = self.runtime()
        out = r.tick(tick(0, VOICE_STALE_MS + 1, event("voice.ready", 0, 0, "ready")))
        self.assertEqual(out["suspension_reason"], "voice_event_stale")
        self.assertIsNone(out["last_voice_sequence"])

    def test_gap_and_reconnect_never_resume(self):
        r = self.capturing()
        out = r.tick(tick(3, 30, event("capture.ended", 4, 30, "captured", C)))
        self.assertEqual(out["suspension_reason"], "voice_sequence_gap")
        out = r.tick(tick(4, 40, event("heartbeat", 3, 40, "capturing", C)))
        self.assertEqual(out["event_decision"], "blocked_resync")
        self.assertEqual(composition(out)["functional_scene"], "connecting")

    def test_transport_loss_is_sticky(self):
        r = self.capturing()
        out = r.tick(tick(3, 30, transport_available=False))
        self.assertEqual(out["suspension_reason"], "transport_lost")
        out = r.tick(tick(4, 40))
        self.assertEqual(out["suspension_reason"], "transport_lost")
        self.assertEqual(composition(out)["microphone_state"], "unknown")
        self.assertFalse(composition(out)["voice_sample_current"])

    def test_replay_wrong_turn_scope_time_and_illegal_transition(self):
        r = self.capturing()
        cases = [
            (tick(3, 30, event("capture.ended", 2, 30, "captured", C)), "VOICE_SEQUENCE_REPLAY"),
            (tick(3, 30, event("capture.ended", 3, 20, "captured", C)), "VOICE_TIMESTAMP_NOT_ADVANCED"),
            (tick(3, 30, event("capture.ended", 3, 31, "captured", C)), "VOICE_EVENT_FROM_FUTURE"),
            (tick(3, 30, event("capture.ended", 3, 30, "captured", "f"*32)), "WRONG_TURN"),
            (tick(3, 30, event("playback.started", 3, 30, "playing", C)), "INVALID_VOICE_TRANSITION"),
            (tick(3, 30, producer_session_id="f"*32), "WRONG_RUNTIME_SCOPE"),
            (tick(3, 30, source_kind="live"), "SYNTHETIC_TICKS_ONLY"),
            (tick(3, 19), "TICK_CLOCK_REGRESSED"),
            (tick(4, 30), "TICK_SEQUENCE_NOT_CONTIGUOUS"),
        ]
        for frame, error in cases:
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                r.tick(frame)
        self.assertEqual(r.tick(tick(3, 30))["last_voice_sequence"], 2)

    def test_error_interrupts_and_explicit_recovery(self):
        r = self.ready()
        g = {"scene": "friendly", "gesture_id": "d"*32, "requested_monotonic_ms": 10}
        out = r.tick(tick(1, 10, gesture_request=g))
        self.assertEqual(out["director"]["gesture_decision"], "admitted")
        out = r.tick(tick(2, 20, event("voice.error", 1, 20, "fault")))
        self.assertEqual(out["director"]["previous_gesture_transition"], "interrupted")
        self.assertTrue(out["fault_latched"])
        with self.assertRaisesRegex(ValueError, "TURN_START_NOT_READY"):
            r.tick(tick(3, 30, event("turn.started", 2, 30, "waiting_capture", C)))
        out = r.tick(tick(3, 30, event("heartbeat", 2, 30, "fault")))
        self.assertTrue(out["fault_latched"])
        out = r.tick(tick(4, 40, event("voice.ready", 3, 40, "ready"), gesture_request=g))
        self.assertFalse(out["fault_latched"])
        self.assertEqual(out["director"]["gesture_decision"], "duplicate_ignored")

    def test_fault_survives_stale_as_diagnostic_not_false_freshness(self):
        r = self.ready()
        r.tick(tick(1, 10, event("voice.error", 1, 10, "fault")))
        out = r.tick(tick(2, 11 + VOICE_STALE_MS))
        self.assertTrue(out["fault_latched"])
        self.assertTrue(out["resync_required"])
        self.assertEqual(composition(out)["functional_scene"], "connecting")

    def test_old_turn_not_reused_after_cancel(self):
        r = self.capturing()
        r.tick(tick(3, 30, event("turn.cancelled", 3, 30, "ready", C)))
        with self.assertRaisesRegex(ValueError, "TURN_ID_REPLAY"):
            r.tick(tick(4, 40, event("turn.started", 4, 40, "waiting_capture", C)))
        self.assertEqual(r.tick(tick(4, 40))["last_accepted_stage"], "ready")

    def test_turn_memory_bound_no_eviction(self):
        r = self.ready()
        for i in range(MAX_TURNS):
            turn = f"{i:032x}"
            n = 2*i+1
            r.tick(tick(n, n, event("turn.started", n, n, "waiting_capture", turn)))
            r.tick(tick(n+1, n+1, event("turn.cancelled", n+1, n+1, "ready", turn)))
        n = 2*MAX_TURNS+1
        with self.assertRaisesRegex(ValueError, "TURN_CAPACITY_REACHED"):
            r.tick(tick(n, n, event("turn.started", n, n, "waiting_capture", "f"*32)))
        out = r.tick(tick(n, n))
        self.assertEqual(out["seen_turn_count"], MAX_TURNS)
        self.assertEqual(composition(out)["functional_scene"], "idle")

    def test_gaze_deadline_and_display_independent_ring(self):
        r = self.capturing()
        gaze = {"x": .2, "y": -.2, "observed_monotonic_ms": 25}
        out = r.tick(tick(3, 25, gaze=gaze))
        self.assertEqual(out["next_tick_due_monotonic_ms"], 25 + GAZE_STALE_MS + 1)
        ring = composition(out)["ring_intent"]
        display = {"link_state": "lost", "eyes_enabled": True, "reduced_motion": True}
        out = r.tick(tick(4, 26 + GAZE_STALE_MS, display=display, gaze=gaze))
        self.assertEqual(composition(out)["eyes_scene"], "link_lost")
        self.assertEqual(composition(out)["ring_intent"], ring)
        self.assertEqual(composition(out)["gaze_status"], "expired_centered")

    def test_gesture_expires_to_current_phase(self):
        r = self.ready()
        g = {"scene": "friendly", "gesture_id": "d"*32, "requested_monotonic_ms": 10}
        out = r.tick(tick(1, 10, gesture_request=g))
        remaining = composition(out)["social_overlay"]["remaining_ms"]
        self.assertEqual(out["next_tick_due_monotonic_ms"], min(10 + remaining, VOICE_STALE_MS + 1))
        # Heartbeats can preserve a valid functional phase, not restart a clip.
        now = 10 + remaining
        # The recipe can outlast the first Voice TTL. Refresh in finite increments.
        i = 2
        t = 1000
        while t < now:
            r.tick(tick(i, t, event("heartbeat", i-1, t, "ready")))
            t += 1000
            i += 1
        out = r.tick(tick(i, now))
        self.assertEqual(out["director"]["previous_gesture_transition"], "expired")
        self.assertEqual(composition(out)["functional_scene"], "idle")

    def test_invalid_composition_does_not_commit_event(self):
        r = self.ready()
        f = tick(1, 10, event("turn.started", 1, 10, "waiting_capture", C), display={})
        with self.assertRaises(ValueError):
            r.tick(f)
        out = r.tick(tick(1, 10, event("turn.started", 1, 10, "waiting_capture", C)))
        self.assertEqual(out["seen_turn_count"], 1)

    def test_integer_bounds_and_no_overflow_deadline(self):
        r = self.runtime()
        out = r.tick(tick(0, MAX_TIME, event("voice.ready", 0, MAX_TIME, "ready")))
        self.assertIsNone(out["next_tick_due_monotonic_ms"])
        with self.assertRaises(ValueError):
            r.tick(tick(1, MAX_TIME+1))
        with self.assertRaises(ValueError):
            self.runtime().tick(tick(True, 0))

    def test_cli_finite_and_no_partial_output(self):
        cmd = [sys.executable, "-O", str(ROOT / "scripts/director_runtime_preview.py")]
        result = subprocess.run(cmd, capture_output=True, check=True, timeout=30)
        rows = json.loads(result.stdout)
        self.assertEqual(len(rows), 18)
        exported = subprocess.run([*cmd, "--frame-index", "8"], capture_output=True, check=True, timeout=30)
        self.assertEqual(json.loads(exported.stdout), composition(rows[8]))
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bad.json"
            f = tick(0, 0, event("voice.ready", 0, 0, "ready"))
            p.write_text(json.dumps([f, tick(1, 1, source_kind="live")]))
            failed = subprocess.run([*cmd, "--input", str(p)], capture_output=True, timeout=30)
            self.assertEqual(failed.returncode, 2)
            self.assertEqual(failed.stdout, b"")


if __name__ == "__main__":
    unittest.main()
