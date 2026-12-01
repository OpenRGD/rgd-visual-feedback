"""C.4A: deterministic continuity, owner parity, bypass and timing tests."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from rgd_visual.director_runtime import DirectorRuntime, TICK_SCHEMA
from rgd_visual.expression_director import MAX_TIME
from rgd_visual.expression_packs import load_pack
from rgd_visual.expressions import plan_eye_preview, validate_expression
from rgd_visual.expressive_continuity import (
    ExpressiveContinuity, GEOMETRY_MS, GAZE_MS, MIN_OPENNESS, blink_sample, smoothstep,
)

ROOT = Path(__file__).resolve().parents[1]
ROBOT, A, B, C = "demo-continuity", "a"*32, "b"*32, "c"*32


def event(kind, seq, now, stage, turn=None):
    return {"kind": kind, "sequence": seq, "turn_id": turn, "observed_monotonic_ms": now,
            "stage": stage, "capture_confirmed": stage == "capturing", "playback_confirmed": stage == "playing"}


def tick(seq, now, evt=None, **extra):
    return {"schema_version": TICK_SCHEMA, "source_kind": "operator_synthetic_preview", "robot_id": ROBOT,
            "session_id": A, "producer_session_id": B, "sequence": seq, "now_monotonic_ms": now,
            "transport_available": True, "event": evt, "display": {"link_state": "ready", "eyes_enabled": True, "reduced_motion": False},
            "gaze": None, "gesture_request": None, **extra}


def comp(row):
    return row["runtime"]["director"]["composition"]


def target(row):
    return comp(row)["expression"]["eyes"]


def left(row, field="openness"):
    return row["sampled_eyes"]["left"][field]


def gaze(t, x, y=0):
    return {"observed_monotonic_ms": t, "x": x, "y": y}


def gesture(t, scene, gid="d"*32):
    return {"gesture_id": gid, "scene": scene, "requested_monotonic_ms": t}


class ContinuityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = load_pack(ROOT / "packs/eyes/core-v0.1.json")

    def runtime(self):
        return ExpressiveContinuity(self.pack, robot_id=ROBOT, session_id=A, producer_session_id=B)

    def ready(self):
        r = self.runtime()
        start = r.tick(tick(0, 0, event("voice.ready", 0, 0, "ready")))
        return r, start

    def test_owner_parity_and_schema_for_full_trace(self):
        from jsonschema import Draft202012Validator
        from referencing import Registry, Resource
        schemas = [json.loads(p.read_bytes()) for p in (ROOT / "contracts").glob("*.schema.json")]
        registry = Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in schemas)
        schema = next(s for s in schemas if s["$id"].endswith("/expressive-continuity-result.v0.1"))
        validator = Draft202012Validator(schema, registry=registry)
        frames = json.loads((ROOT / "examples/expressions/expressive-continuity.synthetic.json").read_bytes())
        first = frames[0]
        args = {k: first[k] for k in ("robot_id", "session_id", "producer_session_id")}
        runtime = DirectorRuntime(self.pack, **args)
        preview = ExpressiveContinuity(self.pack, **args)
        again = ExpressiveContinuity(self.pack, **args)
        for f in frames:
            row = preview.tick(f)
            self.assertEqual(row, again.tick(f))
            self.assertEqual(row["runtime"], runtime.tick(f))
            validator.validate(row)
            recipe = deepcopy(comp(row)["expression"])
            recipe["eyes"] = row["sampled_eyes"]
            validate_expression(recipe)
            self.assertEqual(row["sampled_eye_frames"], plan_eye_preview(recipe)["eye_frames"])
            self.assertFalse(row["hardware_commands_sent"])
            self.assertFalse(row["physical_output_observed"])
            for side in ("left", "right"):
                for k in ("gaze_x", "gaze_y", "pupil_scale", "brow_tilt_deg"):
                    self.assertEqual(row["sampled_eyes"][side][k], row["base_eyes"][side][k])
            self.assertFalse(validator.is_valid({**row, "hardware_commands_sent": True}))
        self.assertTrue(len(frames) > 18)

    def test_functional_palette_ring_and_labels_switch_immediately(self):
        r, start = self.ready()
        r.tick(tick(1, 10, event("turn.started", 1, 10, "waiting_capture", C)))
        change = r.tick(tick(2, 20, event("capture.started", 2, 20, "capturing", C)))
        self.assertEqual(comp(change)["functional_scene"], "listening")
        self.assertEqual(comp(change)["ring_intent"]["color"], "#0050FF")
        self.assertEqual(comp(change)["expression"]["palette"]["iris"], "#0050FF")
        self.assertNotEqual(change["sampled_eyes"], target(change))
        self.assertEqual(change["geometry_transition"], "retargeted")
        self.assertEqual(change["presentation_mode"], "sampled_static_no_local_animation")

    def test_smooth_endpoints_and_no_heartbeat_restart(self):
        r, start = self.ready()
        g = gesture(100, "friendly")
        first = r.tick(tick(1, 100, gesture_request=g))
        self.assertEqual(first["geometry_remaining_ms"], GEOMETRY_MS)
        self.assertEqual(first["base_eyes"], start["base_eyes"])
        half = r.tick(tick(2, 100 + GEOMETRY_MS//2,
                           event("heartbeat", 1, 100 + GEOMETRY_MS//2, "ready")))
        self.assertAlmostEqual(left(half), (left(start) + target(first)["left"]["openness"])/2)
        self.assertEqual(half["geometry_remaining_ms"], GEOMETRY_MS//2)
        end = r.tick(tick(3, 100 + GEOMETRY_MS))
        self.assertEqual(end["sampled_eyes"], target(end))
        self.assertEqual(end["geometry_transition"], "settled")

    def test_retarget_at_same_time_is_position_continuous(self):
        r, _ = self.ready()
        r.tick(tick(1, 100, gesture_request=gesture(100, "friendly")))
        before = r.tick(tick(2, 180))
        after = r.tick(tick(3, 180, gesture_request=gesture(180, "surprised", "e"*32)))
        self.assertEqual(after["geometry_transition"], "retargeted")
        self.assertEqual(before["base_eyes"], after["base_eyes"])
        self.assertEqual(after["runtime"]["director"]["previous_gesture_transition"], "replaced")
        end = r.tick(tick(4, 180 + GEOMETRY_MS))
        self.assertEqual(end["base_eyes"], target(end))

    def test_natural_expiry_has_no_social_geometry_tail(self):
        r, _ = self.ready()
        first = r.tick(tick(1, 100, gesture_request=gesture(100, "friendly")))
        expires = 100 + comp(first)["social_overlay"]["remaining_ms"]
        r.tick(tick(2, expires - 1))
        out = r.tick(tick(3, expires))
        self.assertTrue(out["gesture_geometry_cut"])
        self.assertEqual(out["geometry_remaining_ms"], 0)
        self.assertIsNone(comp(out)["social_overlay"])
        self.assertEqual(out["base_eyes"], target(out))

    def test_incompatible_gesture_does_not_bleed_into_listening(self):
        r, _ = self.ready()
        r.tick(tick(1, 10, event("turn.started", 1, 10, "waiting_capture", C),
                    gesture_request=gesture(10, "curious")))
        out = r.tick(tick(2, 100, event("capture.started", 2, 100, "capturing", C)))
        self.assertTrue(out["gesture_geometry_cut"])
        self.assertEqual(out["sampled_eyes"], target(out))
        self.assertEqual(comp(out)["functional_scene"], "listening")

    def test_gaze_is_independent_and_retargetable(self):
        r, _ = self.ready()
        r.tick(tick(1, 100, gesture_request=gesture(100, "friendly"), gaze=gaze(100, .6)))
        mid = r.tick(tick(2, 160, gaze=gaze(100, .6)))
        self.assertAlmostEqual(left(mid, "gaze_x"), .3)
        self.assertEqual(mid["geometry_remaining_ms"], GEOMETRY_MS - 60)
        changed = r.tick(tick(3, 160, gaze=gaze(160, -.6)))
        self.assertAlmostEqual(left(changed, "gaze_x"), .3)
        self.assertEqual(changed["gaze_transition"], "retargeted")
        end = r.tick(tick(4, 160 + GAZE_MS, gaze=gaze(160, -.6)))
        self.assertAlmostEqual(left(end, "gaze_x"), -.6)
        self.assertEqual(end["geometry_remaining_ms"], GEOMETRY_MS - 60 - GAZE_MS)

    def test_stale_gaze_snaps_to_owner_neutral(self):
        r, _ = self.ready()
        r.tick(tick(1, 100, gaze=gaze(100, .6, -.4)))
        before = r.tick(tick(2, 800, gaze=gaze(100, .6, -.4)))
        self.assertEqual(left(before, "gaze_x"), .6)
        expired = r.tick(tick(3, 801, gaze=gaze(100, .6, -.4)))
        self.assertEqual(comp(expired)["gaze_status"], "expired_centered")
        self.assertEqual(left(expired, "gaze_x"), 0)
        self.assertEqual(left(expired, "gaze_y"), 0)
        self.assertEqual(expired["gaze_remaining_ms"], 0)

    def test_withdrawn_gaze_never_lingers(self):
        r, _ = self.ready()
        r.tick(tick(1, 100, gaze=gaze(100, .6)))
        r.tick(tick(2, 220, gaze=gaze(100, .6)))
        out = r.tick(tick(3, 221))
        self.assertEqual(out["gaze_transition"], "snapped")
        self.assertEqual(left(out, "gaze_x"), 0)

    def test_fault_and_transport_loss_snap_both_channels(self):
        r, _ = self.ready()
        r.tick(tick(1, 100, gesture_request=gesture(100, "friendly"), gaze=gaze(100, .6)))
        fault = r.tick(tick(2, 120, event("voice.error", 1, 120, "fault"), gaze=gaze(100, .6)))
        self.assertEqual(fault["hard_cut_reason"], "fault")
        self.assertEqual(fault["sampled_eyes"], target(fault))
        self.assertEqual(comp(fault)["ring_intent"]["color"], "#FF0000")
        loss = r.tick(tick(3, 140, transport_available=False))
        self.assertEqual(loss["hard_cut_reason"], "source_unavailable")
        self.assertEqual(loss["sampled_eyes"], target(loss))
        self.assertEqual(comp(loss)["ring_intent"]["brightness"], 0)

    def test_watchdog_cannot_be_hidden_by_animation(self):
        r, _ = self.ready()
        r.tick(tick(1, 1900, gesture_request=gesture(1900, "friendly")))
        boundary = r.tick(tick(2, 2000))
        self.assertTrue(comp(boundary)["voice_sample_current"])
        expired = r.tick(tick(3, 2001))
        self.assertTrue(expired["runtime"]["resync_required"])
        self.assertEqual(expired["sampled_eyes"], target(expired))
        self.assertEqual(expired["geometry_remaining_ms"], 0)
        self.assertFalse(expired["blink_active"])

    def test_display_off_and_recovery_no_old_motion(self):
        r, _ = self.ready()
        r.tick(tick(1, 10, gesture_request=gesture(10, "friendly")))
        off = {"link_state": "ready", "eyes_enabled": False, "reduced_motion": False}
        blank = r.tick(tick(2, 30, display=off))
        self.assertTrue(comp(blank)["blank_pixels_intent"])
        self.assertEqual(blank["hard_cut_reason"], "eyes_disabled")
        self.assertEqual(blank["sampled_eyes"], target(blank))
        self.assertEqual(comp(blank)["ring_intent"]["color"], "#FFFFFF")
        recovered = r.tick(tick(3, 40))
        self.assertEqual(recovered["hard_cut_reason"], "initial_or_recovery")
        self.assertEqual(recovered["sampled_eyes"], target(recovered))

    def test_reduced_motion_mid_transition(self):
        r, _ = self.ready()
        r.tick(tick(1, 100, gaze=gaze(100, .5), gesture_request=gesture(100, "friendly")))
        display = {"link_state": "ready", "eyes_enabled": True, "reduced_motion": True}
        reduced = r.tick(tick(2, 150, display=display, gaze=gaze(100, .5)))
        self.assertEqual(reduced["hard_cut_reason"], "reduced_motion")
        self.assertEqual(reduced["sampled_eyes"], target(reduced))
        self.assertEqual(reduced["geometry_remaining_ms"], 0)
        self.assertFalse(reduced["blink_active"])
        self.assertEqual(reduced["blink_fraction"], 0)

    def blink_ready(self):
        r, start = self.ready()
        interval = comp(start)["expression"]["animation"]["blink_interval_ms"]
        duration = comp(start)["expression"]["animation"]["blink_duration_ms"]
        for n, t in enumerate(range(1000, interval, 1000), 1):
            r.tick(tick(n, t, event("heartbeat", n, t, "ready")))
        seq = len(range(1000, interval, 1000)) + 1
        return r, seq, interval, duration

    def test_recipe_blink_close_open_and_bounded_schedule(self):
        r, seq, interval, duration = self.blink_ready()
        start = r.tick(tick(seq, interval))
        self.assertTrue(start["blink_active"])
        self.assertEqual(start["blink_fraction"], 0)
        peak = r.tick(tick(seq+1, interval + duration*2//5))
        self.assertEqual(peak["blink_fraction"], 1)
        self.assertEqual(left(peak), MIN_OPENNESS)
        self.assertEqual(peak["base_eyes"], target(peak))
        end = r.tick(tick(seq+2, interval + duration))
        self.assertFalse(end["blink_active"])
        self.assertEqual(end["sampled_eyes"], target(end))

    def test_blink_reduced_motion_cancels_and_does_not_resume(self):
        r, seq, interval, duration = self.blink_ready()
        peak = r.tick(tick(seq, interval + duration*2//5))
        self.assertEqual(peak["blink_fraction"], 1)
        reduced = {"link_state": "ready", "eyes_enabled": True, "reduced_motion": True}
        out = r.tick(tick(seq+1, interval + duration*2//5, display=reduced))
        self.assertFalse(out["blink_active"])
        self.assertEqual(out["sampled_eyes"], target(out))
        resumed = r.tick(tick(seq+2, interval + duration*2//5 + 1))
        self.assertFalse(resumed["blink_active"])
        self.assertEqual(resumed["sampled_eyes"], target(resumed))

    def test_blink_missed_cycles_not_replayed(self):
        self.assertEqual(blink_sample(0, 0, 5200, 140), (False, 0.0, 5200))
        # Jump past multiple complete cycles to a stable open interval.
        self.assertEqual(blink_sample(0, 22000, 5200, 140), (False, 0.0, 26560))
        active, fraction, due = blink_sample(0, 5200 + 56, 5200, 140)
        self.assertTrue(active)
        self.assertEqual(fraction, 1)
        self.assertEqual(due, 5276)

    def test_sampling_math_monotonic_and_bounded(self):
        values = [smoothstep(i/1000) for i in range(1001)]
        self.assertEqual(values[0], 0)
        self.assertEqual(values[-1], 1)
        self.assertTrue(all(0 <= x <= 1 for x in values))
        self.assertEqual(values, sorted(values))

    def test_next_sample_hint_respects_owner_deadline(self):
        r, _ = self.ready()
        out = r.tick(tick(1, 1990, gesture_request=gesture(1990, "friendly")))
        self.assertEqual(out["next_sample_due_monotonic_ms"], 2001)
        self.assertLess(out["next_sample_due_monotonic_ms"], 1990 + GEOMETRY_MS)

    def test_maximum_clock_and_atomic_rejection(self):
        r = self.runtime()
        at_max = r.tick(tick(0, MAX_TIME, event("voice.ready", 0, MAX_TIME, "ready")))
        self.assertIsNone(at_max["next_sample_due_monotonic_ms"])
        r, _ = self.ready()
        with self.assertRaises(ValueError):
            r.tick(tick(1, 100, display={}))
        out = r.tick(tick(1, 100, gesture_request=gesture(100, "friendly")))
        self.assertEqual(out["geometry_remaining_ms"], GEOMETRY_MS)

    def test_cli_no_partial_output_and_single_sample(self):
        cmd = [sys.executable, "-O", str(ROOT / "scripts/expressive_continuity_preview.py")]
        full = subprocess.run(cmd, check=True, capture_output=True, timeout=30)
        rows = json.loads(full.stdout)
        exported = subprocess.run([*cmd, "--sample-index", "3"], check=True, capture_output=True, timeout=30)
        self.assertEqual(json.loads(exported.stdout), rows[3])
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bad.json"
            p.write_text(json.dumps([tick(0, 0, event("voice.ready", 0, 0, "ready")),
                                     tick(1, 1, source_kind="live")]))
            failed = subprocess.run([*cmd, "--input", str(p)], capture_output=True, timeout=30)
            self.assertEqual(failed.returncode, 2)
            self.assertEqual(failed.stdout, b"")


if __name__ == "__main__":
    unittest.main()
