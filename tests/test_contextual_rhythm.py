"""C.4B: one sampling owner, contextual timing and bounded cue effects."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from rgd_visual.contextual_rhythm import (
    ContextualRhythm, BLINK_OFFSET_MS, MICRO_OFFSET_MS, MICRO_DURATION_MS,
    FAST_GAZE_MS, BLINK_REFRACTORY_MS, BREATH_OPENNESS, MICRO_OPENNESS,
    breath_wave,
)
from rgd_visual.expressive_continuity import ExpressiveContinuity, GAZE_MS
from rgd_visual.director_runtime import DirectorRuntime, TICK_SCHEMA
from rgd_visual.expression_director import MAX_TIME
from rgd_visual.expression_packs import load_pack
from rgd_visual.expressions import plan_eye_preview, validate_expression

ROOT = Path(__file__).resolve().parents[1]
ROBOT, A, B, C = "demo-rhythm", "a"*32, "b"*32, "c"*32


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


def gaze(t, x, y=0):
    return {"observed_monotonic_ms": t, "x": x, "y": y}


def gesture(t, scene, gid="d"*32):
    return {"gesture_id": gid, "scene": scene, "requested_monotonic_ms": t}


class RhythmTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = load_pack(ROOT / "packs/eyes/core-v0.1.json")

    def runtime(self, cls=ContextualRhythm):
        return cls(self.pack, robot_id=ROBOT, session_id=A, producer_session_id=B)

    def ready(self):
        r = self.runtime()
        start = r.tick(tick(0, 0, event("voice.ready", 0, 0, "ready")))
        return r, start

    def captured(self):
        r, _ = self.ready()
        r.tick(tick(1, 100, event("turn.started", 1, 100, "waiting_capture", C)))
        r.tick(tick(2, 200, event("capture.started", 2, 200, "capturing", C)))
        row = r.tick(tick(3, 300, event("capture.ended", 3, 300, "captured", C)))
        return r, row

    def speaking(self):
        r, _ = self.captured()
        r.tick(tick(4, 400, event("inference.started", 4, 400, "thinking", C)))
        r.tick(tick(5, 800, event("playback.started", 5, 800, "playing", C)))
        return r

    def test_full_fixture_schema_determinism_and_original_runtime_parity(self):
        from jsonschema import Draft202012Validator
        from referencing import Registry, Resource
        schemas = [json.loads(p.read_bytes()) for p in (ROOT / "contracts").glob("*.schema.json")]
        registry = Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in schemas)
        schema = next(s for s in schemas if s["$id"].endswith("/contextual-rhythm-result.v0.1"))
        validator = Draft202012Validator(schema, registry=registry)
        frames = json.loads((ROOT / "examples/expressions/contextual-rhythm.synthetic.json").read_bytes())
        scope = {k: frames[0][k] for k in ("robot_id", "session_id", "producer_session_id")}
        a = ContextualRhythm(self.pack, **scope)
        b = ContextualRhythm(self.pack, **scope)
        periodic = ExpressiveContinuity(self.pack, **scope)
        source = DirectorRuntime(self.pack, **scope)
        for f in frames:
            row = a.tick(f)
            self.assertEqual(row, b.tick(f))
            self.assertEqual(row["runtime"], periodic.tick(f)["runtime"])
            self.assertEqual(row["runtime"], source.tick(f))
            validator.validate(row)
            recipe = deepcopy(comp(row)["expression"])
            recipe["eyes"] = row["sampled_eyes"]
            validate_expression(recipe)
            self.assertEqual(row["sampled_eye_frames"], plan_eye_preview(recipe)["eye_frames"])
            for side in ("left", "right"):
                for axis in ("gaze_x", "gaze_y"):
                    self.assertEqual(row["sampled_eyes"][side][axis], row["base_eyes"][side][axis])
            self.assertFalse(validator.is_valid({**row, "hardware_commands_sent": True}))
            self.assertFalse(validator.is_valid({**row, "rhythm": {**row["rhythm"], "policy": "live"}}))
        self.assertGreater(len(frames), 47)

    def test_capture_end_does_not_invent_pause_blink(self):
        _, row = self.captured()
        self.assertEqual(comp(row)["functional_scene"], "connecting")
        self.assertEqual(row["rhythm"]["suppression_reason"], "functional_cut")
        self.assertIsNone(row["rhythm"]["blink_clip"])
        self.assertEqual(row["sampled_eyes"], comp(row)["expression"]["eyes"])

    def test_transcription_blink_uses_original_event_time(self):
        r, _ = self.captured()
        row = r.tick(tick(4, 430, event("transcription.started", 4, 400, "transcribing", C)))
        clip = row["rhythm"]["blink_clip"]
        self.assertEqual(row["rhythm"]["cue_decision"], "blink_scheduled")
        self.assertEqual(clip["observed_monotonic_ms"], 400)
        self.assertEqual(clip["start_monotonic_ms"], 400 + BLINK_OFFSET_MS)
        self.assertEqual(clip["status"], "pending")
        start = r.tick(tick(5, clip["start_monotonic_ms"]))
        self.assertTrue(start["blink_active"])
        self.assertEqual(start["blink_fraction"], 0)
        duration = clip["end_monotonic_ms"] - clip["start_monotonic_ms"]
        peak = r.tick(tick(6, clip["start_monotonic_ms"] + duration*2//5))
        self.assertEqual(peak["blink_fraction"], 1)
        self.assertEqual(peak["sampled_eyes"]["left"]["openness"], 0.12)
        self.assertEqual(peak["rhythm"]["blink_kind"], "contextual")
        end = r.tick(tick(7, clip["end_monotonic_ms"]))
        self.assertFalse(end["blink_active"])
        self.assertIsNone(end["rhythm"]["blink_clip"])

    def test_late_cue_does_not_restart_or_backdate(self):
        r, _ = self.captured()
        row = r.tick(tick(4, 400 + BLINK_OFFSET_MS + 1,
                          event("transcription.started", 4, 400, "transcribing", C)))
        self.assertEqual(row["rhythm"]["cue_decision"], "missed_window")
        self.assertIsNone(row["rhythm"]["blink_clip"])
        self.assertFalse(row["blink_active"])
        self.assertEqual(row["runtime"]["last_voice_observed_monotonic_ms"], 400)

    def test_heartbeat_cannot_schedule_or_restart_cue(self):
        r, _ = self.captured()
        a = r.tick(tick(4, 400, event("transcription.started", 4, 400, "transcribing", C)))
        b = r.tick(tick(5, 450, event("heartbeat", 5, 450, "transcribing", C)))
        self.assertEqual(b["rhythm"]["cue_decision"], "not_requested")
        self.assertEqual(a["rhythm"]["blink_clip"], b["rhythm"]["blink_clip"])

    def test_contextual_blink_survives_played_to_ready_same_phase(self):
        r = self.speaking()
        a = r.tick(tick(6, 1000, event("playback.ended", 6, 1000, "played", C)))
        b = r.tick(tick(7, 1010, event("turn.completed", 7, 1010, "ready", C)))
        self.assertEqual(a["rhythm"]["blink_clip"], b["rhythm"]["blink_clip"])
        self.assertEqual(comp(b)["functional_scene"], "idle")
        c = r.tick(tick(8, 1080))
        self.assertEqual(c["rhythm"]["blink_kind"], "contextual")
        self.assertFalse(c["rhythm"]["breath_active"])

    def test_refractory_across_functional_phase_changes(self):
        r, _ = self.captured()
        first = r.tick(tick(4, 400, event("transcription.started", 4, 400, "transcribing", C)))
        self.assertEqual(first["rhythm"]["cue_decision"], "blink_scheduled")
        r.tick(tick(5, 500, event("inference.started", 5, 500, "thinking", C)))
        r.tick(tick(6, 700, event("playback.started", 6, 700, "playing", C)))
        last = r.tick(tick(7, 900, event("playback.ended", 7, 900, "played", C)))
        self.assertEqual(last["rhythm"]["cue_decision"], "refractory")
        self.assertIsNone(last["rhythm"]["blink_clip"])
        self.assertLess(900-400, BLINK_REFRACTORY_MS)

    def test_missed_pending_clip_does_not_replay(self):
        r, _ = self.captured()
        a = r.tick(tick(4, 400, event("transcription.started", 4, 400, "transcribing", C)))
        end = a["rhythm"]["blink_clip"]["end_monotonic_ms"]
        b = r.tick(tick(5, end+10))
        self.assertFalse(b["blink_active"])
        self.assertIsNone(b["rhythm"]["blink_clip"])
        self.assertEqual(b["rhythm"]["cue_decision"], "not_requested")

    def test_phase_change_cancels_pending_and_active_clips(self):
        r, _ = self.captured()
        r.tick(tick(4, 400, event("transcription.started", 4, 400, "transcribing", C)))
        a = r.tick(tick(5, 490))
        self.assertTrue(a["blink_active"])
        b = r.tick(tick(6, 500, event("inference.started", 5, 500, "thinking", C)))
        self.assertIsNone(b["rhythm"]["blink_clip"])
        self.assertFalse(b["blink_active"])
        self.assertEqual(b["rhythm"]["cue_decision"], "micro_scheduled")
        c = r.tick(tick(7, 600, event("playback.started", 6, 600, "playing", C)))
        self.assertIsNone(c["rhythm"]["micro_clip"])
        self.assertEqual(c["rhythm"]["micro_fraction"], 0)

    def test_micro_pulse_is_small_and_never_changes_gaze_or_palette(self):
        r, _ = self.ready()
        a = r.tick(tick(1, 100, event("turn.started", 1, 100, "waiting_capture", C), gaze=gaze(100,.3)))
        clip = a["rhythm"]["micro_clip"]
        self.assertEqual(a["rhythm"]["cue_decision"], "micro_scheduled")
        peak = clip["start_monotonic_ms"] + MICRO_DURATION_MS*2//5
        b = r.tick(tick(2, peak, gaze=gaze(100,.3)))
        self.assertEqual(b["rhythm"]["micro_fraction"], 1)
        self.assertAlmostEqual(b["sampled_eyes"]["left"]["openness"]-b["base_eyes"]["left"]["openness"], MICRO_OPENNESS)
        self.assertEqual(b["sampled_eyes"]["left"]["gaze_x"], b["base_eyes"]["left"]["gaze_x"])
        self.assertEqual(comp(b)["functional_scene"], "awaiting_user")
        c = r.tick(tick(3, clip["end_monotonic_ms"], gaze=gaze(100,.3)))
        self.assertIsNone(c["rhythm"]["micro_clip"])
        self.assertEqual(c["sampled_eyes"], c["base_eyes"])

    def test_social_gesture_preempts_ornaments(self):
        r, _ = self.ready()
        row = r.tick(tick(1, 100, event("turn.started", 1, 100, "waiting_capture", C),
                          gesture_request=gesture(100,"curious")))
        self.assertIsNotNone(comp(row)["social_overlay"])
        self.assertEqual(row["rhythm"]["suppression_reason"], "social_overlay")
        self.assertEqual(row["rhythm"]["cue_decision"], "suppressed")
        self.assertEqual(row["sampled_eyes"], row["base_eyes"])
        self.assertIsNone(row["rhythm"]["micro_clip"])

    def test_idle_breathing_uses_recipe_and_not_heartbeat_clock(self):
        r, first = self.ready()
        self.assertTrue(first["rhythm"]["breath_active"])
        self.assertEqual(first["rhythm"]["breath_fraction"], 0)
        r.tick(tick(1, 1000, event("heartbeat", 1, 1000, "ready")))
        r.tick(tick(2, 2000, event("heartbeat", 2, 2000, "ready")))
        peak = r.tick(tick(3, 2400))
        self.assertEqual(peak["rhythm"]["breath_period_ms"], 4800)
        self.assertEqual(peak["rhythm"]["breath_fraction"], 1)
        self.assertAlmostEqual(peak["sampled_eyes"]["left"]["openness"]-peak["base_eyes"]["left"]["openness"], BREATH_OPENNESS)
        self.assertEqual(breath_wave(0, 4800, 4800), 0)

    def test_breathing_speaking_is_not_audio_prosody_and_listening_still(self):
        r = self.speaking()
        row = r.tick(tick(6, 900))
        self.assertEqual(row["rhythm"]["breath_period_ms"], 3600)
        self.assertTrue(row["rhythm"]["breath_active"])
        r, _ = self.ready()
        r.tick(tick(1,100,event("turn.started",1,100,"waiting_capture",C)))
        out = r.tick(tick(2,200,event("capture.started",2,200,"capturing",C)))
        self.assertFalse(out["rhythm"]["breath_active"])
        self.assertEqual(out["rhythm"]["breath_period_ms"],0)

    def test_reduced_motion_cuts_active_micro_and_restarts_no_old_pulse(self):
        r,_ = self.ready()
        r.tick(tick(1,100,event("turn.started",1,100,"waiting_capture",C)))
        display = {"link_state":"ready","eyes_enabled":True,"reduced_motion":True}
        out = r.tick(tick(2,220,display=display))
        self.assertEqual(out["hard_cut_reason"],"reduced_motion")
        self.assertEqual(out["rhythm"]["suppression_reason"],"functional_cut")
        self.assertEqual(out["sampled_eyes"],comp(out)["expression"]["eyes"])
        resumed = r.tick(tick(3,230))
        self.assertIsNone(resumed["rhythm"]["micro_clip"])
        self.assertFalse(resumed["blink_active"])

    def test_fault_loss_and_watchdog_preempt_every_decoration(self):
        r = self.speaking()
        fault = r.tick(tick(6,900,event("voice.error",6,900,"fault",C)))
        self.assertEqual(fault["hard_cut_reason"],"fault")
        self.assertEqual(fault["sampled_eyes"],comp(fault)["expression"]["eyes"])
        self.assertFalse(fault["rhythm"]["breath_active"])
        self.assertIsNone(fault["rhythm"]["blink_clip"])
        loss = r.tick(tick(7,910,transport_available=False))
        self.assertEqual(loss["hard_cut_reason"],"source_unavailable")
        self.assertFalse(loss["rhythm"]["breath_active"])
        r,_=self.ready()
        expired=r.tick(tick(1,2001))
        self.assertTrue(expired["runtime"]["resync_required"])
        self.assertEqual(expired["sampled_eyes"],comp(expired)["expression"]["eyes"])

    def test_fresh_gaze_fast_only_in_active_interaction_no_direction_invented(self):
        r,_=self.ready()
        a=r.tick(tick(1,100,event("turn.started",1,100,"waiting_capture",C),gaze=gaze(100,.6)))
        self.assertEqual(a["rhythm"]["gaze_track_duration_ms"],FAST_GAZE_MS)
        b=r.tick(tick(2,140,gaze=gaze(100,.6)))
        self.assertAlmostEqual(b["sampled_eyes"]["left"]["gaze_x"],.3)
        c=r.tick(tick(3,140,gaze=gaze(140,-.6)))
        self.assertAlmostEqual(c["sampled_eyes"]["left"]["gaze_x"],.3)
        self.assertEqual(c["gaze_transition"],"retargeted")
        d=r.tick(tick(4,220,gaze=gaze(140,-.6)))
        self.assertAlmostEqual(d["sampled_eyes"]["left"]["gaze_x"],-.6)
        withdrawn=r.tick(tick(5,221))
        self.assertEqual(withdrawn["sampled_eyes"]["left"]["gaze_x"],0)
        self.assertEqual(withdrawn["rhythm"]["gaze_track_duration_ms"],0)

    def test_small_shift_and_idle_use_standard_gaze_track(self):
        r,_=self.ready()
        a=r.tick(tick(1,100,gaze=gaze(100,.6)))
        self.assertEqual(a["rhythm"]["gaze_track_duration_ms"],GAZE_MS)
        r,_=self.ready()
        b=r.tick(tick(1,100,event("turn.started",1,100,"waiting_capture",C),gaze=gaze(100,.1)))
        self.assertEqual(b["rhythm"]["gaze_track_duration_ms"],GAZE_MS)

    def test_context_reanchors_periodic_no_double_blink(self):
        r,_=self.captured()
        a=r.tick(tick(4,400,event("transcription.started",4,400,"transcribing",C)))
        end=a["rhythm"]["blink_clip"]["end_monotonic_ms"]
        r.tick(tick(5,end))
        interval=comp(a)["expression"]["animation"]["blink_interval_ms"]
        seq=6
        for now in range(end+1000,end+interval,1000):
            r.tick(tick(seq,now,event("heartbeat",seq-1,now,"transcribing",C)))
            seq+=1
        before=r.tick(tick(seq,end+interval-1))
        self.assertFalse(before["blink_active"])
        at=r.tick(tick(seq+1,end+interval))
        self.assertTrue(at["blink_active"])
        self.assertEqual(at["rhythm"]["blink_kind"],"spontaneous")

    def test_next_hint_respects_owner_deadline_and_max_time(self):
        r,_=self.captured()
        a=r.tick(tick(4,400,event("transcription.started",4,400,"transcribing",C)))
        self.assertLessEqual(a["next_sample_due_monotonic_ms"],480)
        r,_=self.ready()
        at=r.tick(tick(1,1990))
        self.assertEqual(at["next_sample_due_monotonic_ms"],2001)
        r=self.runtime()
        maxed=r.tick(tick(0,MAX_TIME,event("voice.ready",0,MAX_TIME,"ready")))
        self.assertIsNone(maxed["next_sample_due_monotonic_ms"])

    def test_bad_tick_atomic_and_cli_comparison_no_partial_output(self):
        r,_=self.ready()
        with self.assertRaises(ValueError):
            r.tick(tick(1,100,event("turn.started",1,100,"waiting_capture",C),display={}))
        valid=r.tick(tick(1,100,event("turn.started",1,100,"waiting_capture",C)))
        self.assertEqual(valid["rhythm"]["cue_decision"],"micro_scheduled")
        cmd=[sys.executable,"-O",str(ROOT/"scripts/contextual_rhythm_preview.py"),"--policy","compare"]
        p=subprocess.run(cmd,capture_output=True,check=True,timeout=30)
        rows=json.loads(p.stdout)
        self.assertEqual(len(rows["periodic"]),len(rows["contextual"]))
        self.assertEqual([x["runtime"] for x in rows["periodic"]],[x["runtime"] for x in rows["contextual"]])
        sample=subprocess.run([*cmd,"--sample-index","3"],capture_output=True,check=True,timeout=30)
        self.assertEqual(json.loads(sample.stdout),{k:v[3] for k,v in rows.items()})
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"bad.json"
            f.write_text(json.dumps([tick(0,0,event("voice.ready",0,0,"ready")),tick(1,1,source_kind="live")]))
            bad=subprocess.run([*cmd,"--input",str(f)],capture_output=True,timeout=30)
            self.assertEqual(bad.returncode,2)
            self.assertEqual(bad.stdout,b"")


if __name__ == "__main__":
    unittest.main()
