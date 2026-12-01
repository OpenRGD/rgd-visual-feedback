"""C.4C.2 owner profiles, bounded parameters and exact C.4B parity."""
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from rgd_visual.contextual_rhythm import ContextualRhythm, ProfiledRhythm
from rgd_visual.rhythm_profiles import BOUNDS, PRESETS, Parameters, RhythmProfile, parse_profile, preset
from rgd_visual.expression_packs import load_pack
from rgd_visual.director_runtime import DirectorRuntime
from rgd_visual.expressions import validate_expression, plan_eye_preview

from test_contextual_rhythm import tick, event, gaze, gesture, A, B, C, ROBOT, comp

ROOT = Path(__file__).resolve().parents[1]


class ProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = load_pack(ROOT / "packs/eyes/core-v0.1.json")
        cls.frames = json.loads((ROOT / "examples/expressions/contextual-rhythm.synthetic.json").read_bytes())

    def engine(self, name="natural", profile=None):
        return ProfiledRhythm(self.pack, robot_id=ROBOT, session_id=A, producer_session_id=B,
                              profile=profile or preset(name))

    def test_exact_profiles_and_digest(self):
        for name in PRESETS:
            p = preset(name)
            self.assertEqual(parse_profile(p.record()), p)
            self.assertEqual(parse_profile(p.record()).digest(), p.digest())
            self.assertRegex(p.digest(), r"^sha256:[a-f0-9]{64}$")
        self.assertEqual(len({preset(n).digest() for n in PRESETS}), 4)
        self.assertEqual(preset("natural").parameters, Parameters())
        with self.assertRaises(FrozenInstanceError):
            preset("natural").parameters.geometry_ms = 160

    def test_invalid_bounds_and_types(self):
        for key, (lo, hi) in BOUNDS.items():
            for value in (lo-1, hi+1, True, float(lo), str(lo), None):
                record = preset("natural").record()
                record["profile_id"] = "custom"
                record["parameters"][key] = value
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    parse_profile(record)
        with self.assertRaises(ValueError):
            Parameters(gaze_ms=80, active_gaze_ms=120)
        with self.assertRaises(ValueError):
            Parameters(contextual_blink=1)

    def test_named_preset_cannot_be_forged(self):
        p = preset("natural").record()
        p["parameters"]["geometry_ms"] = 160
        with self.assertRaises(ValueError):
            parse_profile(p)
        p["profile_id"] = "custom"
        self.assertEqual(parse_profile(p).parameters.geometry_ms, 160)
        for k, v in (("grants_authority", True), ("preview_only", False), ("non_actuating", False), ("robot_id", "paky-01")):
            with self.assertRaises(ValueError):
                parse_profile({**p, k: v})

    def test_schema_and_exact_natural_parity(self):
        from jsonschema import Draft202012Validator
        from referencing import Registry, Resource
        schemas = [json.loads(p.read_bytes()) for p in (ROOT / "contracts").glob("*.schema.json")]
        reg = Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in schemas)
        sch = next(s for s in schemas if s["$id"].endswith("/profiled-rhythm-result.v0.1"))
        validator = Draft202012Validator(sch, registry=reg)
        scope = {k: self.frames[0][k] for k in ("robot_id", "session_id", "producer_session_id")}
        baseline = ContextualRhythm(self.pack, **scope)
        engines = {name: ProfiledRhythm(self.pack, profile=preset(name), **scope) for name in PRESETS}
        source = DirectorRuntime(self.pack, **scope)
        different = False
        for frame in self.frames:
            original = baseline.tick(frame)
            expected = source.tick(frame)
            rows = {name: eng.tick(frame) for name, eng in engines.items()}
            natural = deepcopy(rows["natural"])
            natural.pop("profile")
            natural.pop("profile_digest")
            natural["schema_version"] = original["schema_version"]
            self.assertEqual(natural, original)
            different |= rows["expressive"]["sampled_eyes"] != rows["minimal"]["sampled_eyes"]
            for name, row in rows.items():
                validator.validate(row)
                self.assertEqual(row["runtime"], expected)
                self.assertEqual(row["profile_digest"], preset(name).digest())
                recipe = deepcopy(comp(row)["expression"])
                recipe["eyes"] = row["sampled_eyes"]
                validate_expression(recipe)
                self.assertEqual(row["sampled_eye_frames"], plan_eye_preview(recipe)["eye_frames"])
                self.assertFalse(row["hardware_commands_sent"])
        self.assertTrue(different)

    def test_geometry_and_gaze_are_effective(self):
        for name, p in PRESETS.items():
            engine = self.engine(name)
            engine.tick(tick(0, 0, event("voice.ready",0,0,"ready")))
            f = engine.tick(tick(1,100,event("turn.started",1,100,"waiting_capture",C),gaze=gaze(100,.6)))
            self.assertEqual(f["geometry_remaining_ms"], p.geometry_ms)
            self.assertEqual(f["gaze_remaining_ms"], p.active_gaze_ms)
            self.assertEqual(f["rhythm"]["gaze_track_duration_ms"], p.active_gaze_ms)

    def test_minimal_disabled_cues_and_breath(self):
        r = self.engine("minimal")
        a = r.tick(tick(0,0,event("voice.ready",0,0,"ready")))
        self.assertFalse(a["rhythm"]["breath_active"])
        b = r.tick(tick(1,100,event("turn.started",1,100,"waiting_capture",C)))
        self.assertEqual(b["rhythm"]["cue_decision"],"suppressed")
        self.assertIsNone(b["rhythm"]["micro_clip"])
        r.tick(tick(2,200,event("capture.started",2,200,"capturing",C)))
        r.tick(tick(3,300,event("capture.ended",3,300,"captured",C)))
        c = r.tick(tick(4,400,event("transcription.started",4,400,"transcribing",C)))
        self.assertEqual(c["rhythm"]["cue_decision"],"suppressed")
        self.assertIsNone(c["rhythm"]["blink_clip"])

    def test_micro_intensity_and_duration(self):
        for name in ("attentive","natural","expressive"):
            p = PRESETS[name]
            r = self.engine(name)
            r.tick(tick(0,0,event("voice.ready",0,0,"ready")))
            a = r.tick(tick(1,100,event("turn.started",1,100,"waiting_capture",C)))
            clip = a["rhythm"]["micro_clip"]
            self.assertEqual(clip["end_monotonic_ms"]-clip["start_monotonic_ms"],p.micro_duration_ms)
            now=clip["start_monotonic_ms"]+p.micro_duration_ms*2//5
            b = r.tick(tick(2,now))
            self.assertAlmostEqual(b["sampled_eyes"]["left"]["openness"]-b["base_eyes"]["left"]["openness"],
                                   .025*p.micro_intensity_pct/100)

    def test_custom_values_change_blink_and_breath(self):
        p = RhythmProfile("custom", replace(Parameters(), blink_interval_pct=80, blink_duration_pct=120,
                                            breath_period_pct=125, breath_intensity_pct=50))
        r = self.engine(profile=p)
        a = r.tick(tick(0,0,event("voice.ready",0,0,"ready")))
        self.assertEqual(a["rhythm"]["breath_period_ms"],6000)
        r.tick(tick(1,1000,event("heartbeat",1,1000,"ready")))
        r.tick(tick(2,2000,event("heartbeat",2,2000,"ready")))
        at = r.tick(tick(3,3000))
        self.assertEqual(at["rhythm"]["breath_fraction"],1)
        self.assertAlmostEqual(at["sampled_eyes"]["left"]["openness"]-at["base_eyes"]["left"]["openness"],.009)
        r.tick(tick(4,4000,event("heartbeat",3,4000,"ready")))
        before=r.tick(tick(5,4159))
        self.assertFalse(before["blink_active"])
        start=r.tick(tick(6,4160))
        self.assertTrue(start["blink_active"])
        peak=r.tick(tick(7,4160+168*2//5))
        self.assertEqual(peak["blink_fraction"],1)
        self.assertEqual(peak["sampled_eyes"]["left"]["openness"],.12)

    def test_all_profiles_keep_immediate_cut_and_freshness(self):
        for name in PRESETS:
            r=self.engine(name)
            r.tick(tick(0,0,event("voice.ready",0,0,"ready")))
            r.tick(tick(1,100,event("turn.started",1,100,"waiting_capture",C),gaze=gaze(100,.6)))
            reduced={"link_state":"ready","eyes_enabled":True,"reduced_motion":True}
            b=r.tick(tick(2,200,display=reduced,gaze=gaze(100,.6)))
            self.assertEqual(b["sampled_eyes"],comp(b)["expression"]["eyes"])
            self.assertFalse(b["blink_active"])
            stale=r.tick(tick(3,801,gaze=gaze(100,.6)))
            self.assertEqual(stale["sampled_eyes"]["left"]["gaze_x"],0)
            fault=r.tick(tick(4,900,event("voice.error",2,900,"fault",C)))
            self.assertEqual(fault["sampled_eyes"],comp(fault)["expression"]["eyes"])
            self.assertEqual(fault["hard_cut_reason"],"fault")
            loss=r.tick(tick(5,910,transport_available=False))
            self.assertEqual(loss["sampled_eyes"],comp(loss)["expression"]["eyes"])

    def test_cli_export_custom_and_no_partial_output(self):
        cmd=[sys.executable,"-O",str(ROOT/"scripts/profiled_rhythm_preview.py")]
        out=subprocess.run([*cmd,"--preset","attentive","--describe"],check=True,capture_output=True,timeout=30)
        self.assertEqual(json.loads(out.stdout),preset("attentive").record())
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"profile.json"
            profile=preset("natural").record()
            profile["profile_id"]="custom"
            profile["parameters"]["geometry_ms"]=180
            f.write_text(json.dumps(profile))
            out=subprocess.run([*cmd,"--profile",str(f)],check=True,capture_output=True,timeout=30)
            rows=json.loads(out.stdout)
            self.assertEqual(rows[0]["profile"],profile)
            self.assertEqual(rows[0]["profile_digest"],parse_profile(profile).digest())
            profile["parameters"]["geometry_ms"]=0
            f.write_text(json.dumps(profile))
            bad=subprocess.run([*cmd,"--profile",str(f)],capture_output=True,timeout=30)
            self.assertEqual(bad.returncode,2)
            self.assertEqual(bad.stdout,b"")


if __name__ == "__main__":
    unittest.main()
