"""VISUAL-0.3A: executable owner contracts and compatibility checks.

All fixtures are synthetic or explicit status projections; never open a socket,
device or real catalog. jsonschema is test-only.
"""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from rgd_visual.expression_director import ExpressionDirector
from rgd_visual.expression_packs import load_pack
from rgd_visual.expressions import plan_eye_preview, validate_proposal
from rgd_visual.eye_composition import compose_preview, validate_input, PHASES, SOCIAL
from rgd_visual.preview_json import load_preview_json
from rgd_visual.ri_report import project_status
from rgd_visual.voice_events import parse_voice_event

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 2**63 - 1
CONTRACTS = ROOT / "contracts"
FIXTURES = ROOT / "examples/expressions"

try:
    from jsonschema import Draft202012Validator, FormatChecker
    from referencing import Registry, Resource
except ImportError:
    Draft202012Validator = None


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


@unittest.skipIf(Draft202012Validator is None, "Install test-only jsonschema to run conformance")
class OwnerContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schemas = {p.name.split(".v0.")[0] + ".v0." + p.name.split(".v0.")[1][0]: read(p)
                       for p in CONTRACTS.glob("*.schema.json")}
        cls.pack = load_pack(ROOT / "packs/eyes/core-v0.1.json")
        cls.case = read(FIXTURES / "eye-composition-speaking-friendly.synthetic.json")
        cls.frames = read(FIXTURES / "expression-director.synthetic.json")
        cls.registry = Registry()
        seen = set()
        for s in cls.schemas.values():
            Draft202012Validator.check_schema(s)
            if s["$id"] in seen:
                raise AssertionError("Duplicate schema identity")
            seen.add(s["$id"])
            cls.registry = cls.registry.with_resource(s["$id"], Resource.from_contents(s))

    def validator(self, name):
        return Draft202012Validator(self.schemas[name], registry=self.registry,
                                    format_checker=FormatChecker())

    def test_all_owner_contracts_have_unique_local_ids(self):
        self.assertEqual(len(self.schemas), 19)
        self.assertEqual(len(list(CONTRACTS.glob("*.schema.json"))), 19)
        # Resolve only through the local registry: no external fetch fallback.
        for s in self.schemas.values():
            self.assertEqual(s["$schema"], "https://json-schema.org/draft/2020-12/schema")

    def test_embedded_recipe_shapes_do_not_drift(self):
        # Older standalone consumer files embed the recipe for compatibility.
        # Check them against the canonical owner shape, not a second policy.
        def strip_meta(schema):
            return {k: deepcopy(v) for k, v in schema.items()
                    if k not in ("$id", "$schema", "title", "description")}
        canonical = strip_meta(self.schemas["eye-expression.v0.1"])
        for embedded in (self.schemas["eye-pack.v0.1"]["$defs"]["expression"],
                         self.schemas["visual-studio-profile.v0.2"]["$defs"]["eyeExpression"],
                         self.schemas["visual-catalog-snapshot.v0.1"]["$defs"]["eyeExpression"]):
            self.assertEqual(strip_meta(embedded), canonical)
        cognitive = deepcopy(canonical)
        cognitive["properties"]["origin"] = {"const": "cognitive_proposal"}
        self.assertEqual(strip_meta(self.schemas["cognitive-expression-proposal.v0.1"]
                                    ["properties"]["expression"]), cognitive)

    def test_actual_plans_and_compositions_match_output_contracts(self):
        plan = self.validator("eye-frame-plan.v0.1")
        comp = self.validator("eye-compose-result.v0.1")
        for recipe in self.pack["expressions"].values():
            plan.validate(plan_eye_preview(recipe))
        for phase in sorted(PHASES):
            for gesture in (None, *sorted(SOCIAL)):
                inp = deepcopy(self.case)
                inp["voice"].update(phase=phase, observed_monotonic_ms=inp["now_monotonic_ms"],
                                    capture_confirmed=phase == "listening",
                                    playback_confirmed=phase == "speaking")
                inp["microphone"] = {"state": "capturing" if phase == "listening" else "disabled",
                                     "observed_monotonic_ms": inp["now_monotonic_ms"]}
                inp["gesture"] = None if gesture is None else {
                    "scene": gesture, "gesture_id": "a" * 32,
                    "started_monotonic_ms": inp["now_monotonic_ms"]}
                for link, enabled in (("ready", True), ("lost", True), ("connecting", True), ("ready", False)):
                    inp["display"].update(link_state=link, eyes_enabled=enabled)
                    result = compose_preview(self.pack, inp)
                    comp.validate(result)
                    self.assertEqual(result["eye_frame_plan"], plan_eye_preview(result["expression"]))
                    self.assertEqual(result["blank_pixels_intent"], result["eyes_scene"] == "off")
                    self.assertFalse(result["ring_intent"]["applied"])
        stale = deepcopy(self.case)
        stale["now_monotonic_ms"] += 3001
        comp.validate(compose_preview(self.pack, stale))

    def test_actual_director_steps_and_results(self):
        step = self.validator("expression-director-step.v0.1")
        result = self.validator("expression-director-result.v0.1")
        d = ExpressionDirector(self.pack, robot_id=self.frames[0]["composition"]["robot_id"],
                               session_id=self.frames[0]["session_id"])
        for f in self.frames:
            step.validate(f)
            out = d.step(f)
            result.validate(out)
            self.assertEqual(out["robot_id"], out["composition"]["robot_id"])
            self.assertEqual(out["session_id"], f["session_id"])
            self.assertEqual(out["sequence"], f["sequence"])
            self.assertEqual(out["now_monotonic_ms"], f["composition"]["now_monotonic_ms"])
            overlay = out["composition"]["social_overlay"]
            self.assertEqual(out["active_gesture_id"], overlay["gesture_id"] if overlay else None)
            self.assertEqual(out["composition"]["eye_frame_plan"], plan_eye_preview(out["composition"]["expression"]))

    def test_output_authority_and_shape_mutations_are_rejected(self):
        c = compose_preview(self.pack, self.case)
        comp = self.validator("eye-compose-result.v0.1")
        comp.validate(c)
        mutations = [
            {"source_authenticated": True}, {"hardware_commands_sent": True},
            {"physical_output_observed": True}, {"preview_only": False}, {"non_actuating": False},
            {"robot_id": "constructor"}, {"robot_id": "a\n"}, {"robot_id": "prototype"},
            {"ring_intent": {**c["ring_intent"], "applied": True}},
            {"eye_frame_plan": {**c["eye_frame_plan"], "robot_identity_claim": "forged"}},
            {"eye_frame_plan": {**c["eye_frame_plan"], "hardware_commands_sent": True}},
            {"eye_frame_plan": {**c["eye_frame_plan"], "emotion_internal_state_verified": True}},
            {"eye_frame_plan": {**c["eye_frame_plan"], "eye_frames": {
                **c["eye_frame_plan"]["eye_frames"], "left": {
                    **c["eye_frame_plan"]["eye_frames"]["left"], "applied": True}}}},
            {"gesture_status": "visible", "social_overlay": None},
            {"blank_pixels_intent": True}, {"unrecognized": True},
        ]
        for patch in mutations:
            with self.subTest(patch=patch):
                self.assertFalse(comp.is_valid({**c, **patch}))
        d = ExpressionDirector(self.pack, robot_id=self.frames[0]["composition"]["robot_id"],
                               session_id=self.frames[0]["session_id"])
        output = d.step(self.frames[0])
        validator = self.validator("expression-director-result.v0.1")
        for patch in ({"actuation_enabled": True}, {"source_kind": "live"},
                      {"seen_gesture_count": 257}, {"active_gesture_id": None},
                      {"previous_gesture_transition": "expired", "ended_gesture_id": None},
                      {"sequence": LIMIT + 1},
                      {"composition": {**output["composition"], "physical_output_observed": True}}):
            self.assertFalse(validator.is_valid({**output, **patch}))

    def test_exact_int64_bound_matches_python_legacy_and_preview(self):
        v = {"version": 1, "command": "voice_event",
             "schema_version": "openrgd.visual.voice-event.v0.1-candidate", "source": "rgd-voice",
             "session_id": "a" * 32, "sequence": LIMIT, "event": "voice.ready"}
        proposal = read(FIXTURES / "cognitive-meraviglia.proposal.json")
        proposal["source_sequence"] = LIMIT
        sample = read(ROOT / "tests/fixtures/ri/legacy-status.synthetic.json")
        sample["voice_event"]["last_sequence"] = LIMIT
        inp = deepcopy(self.case)
        inp["now_monotonic_ms"] = LIMIT
        for key in ("voice", "microphone", "gaze"):
            if inp[key] is not None:
                inp[key]["observed_monotonic_ms"] = LIMIT
        if inp["gesture"] is not None:
            inp["gesture"]["started_monotonic_ms"] = LIMIT
        for schema_name, data, fn, key in [
            ("voice-event.v0.1", v, parse_voice_event, "sequence"),
            ("cognitive-expression-proposal.v0.1", proposal, validate_proposal, "source_sequence"),
            ("eye-compose-input.v0.1", inp, validate_input, "now_monotonic_ms"),
        ]:
            validator = self.validator(schema_name)
            validator.validate(data)
            fn(data)
            too_large = {**data, key: LIMIT + 1}
            self.assertFalse(validator.is_valid(too_large))
            with self.assertRaises(ValueError):
                fn(too_large)
        report = project_status(sample, input_kind="synthetic")
        validator = self.validator("ri-status-report.v0.1")
        validator.validate(report)
        report["reports"][1]["data"]["sequence"] = LIMIT + 1
        self.assertFalse(validator.is_valid(report))
        sample["voice_event"]["last_sequence"] = LIMIT + 1
        with self.assertRaises(ValueError):
            project_status(sample, input_kind="synthetic")

    def test_reserved_scope_and_non_string_enums_fail_closed(self):
        validator = self.validator("eye-compose-input.v0.1")
        for robot in ("constructor", "prototype", "__proto__"):
            data = {**self.case, "robot_id": robot}
            self.assertFalse(validator.is_valid(data))
            with self.assertRaises(ValueError):
                validate_input(data)
            with self.assertRaises(ValueError):
                ExpressionDirector(self.pack, robot_id=robot, session_id="a" * 32)
        for field, key in (("voice", "phase"), ("gesture", "scene")):
            for bad in ([], {}, 123, None):
                data = deepcopy(self.case)
                data[field][key] = bad
                self.assertFalse(validator.is_valid(data))
                with self.assertRaises(ValueError):
                    validate_input(data)


class PreviewFileBoundary(unittest.TestCase):
    def test_bounded_reader_rejects_ambiguous_or_invalid_json(self):
        with TemporaryDirectory() as temp:
            p = Path(temp) / "preview.json"
            for raw in (b'', b'{"x":1,"x":2}', b'{"x":{"a":1,"\\u0061":2}}',
                        b'{"x":NaN}', b'{"x":Infinity}', b'\xff', b' ' * 129):
                p.write_bytes(raw)
                with self.subTest(raw=raw):
                    with self.assertRaises((ValueError, UnicodeError)):
                        load_preview_json(p, limit=128)
            p.write_text('{"x":1}')
            self.assertEqual(load_preview_json(p, limit=128), {"x": 1})
            link = Path(temp) / "symlink.json"
            link.symlink_to(p)
            with self.assertRaises(ValueError):
                load_preview_json(link, limit=128)

    def test_both_preview_commands_reject_duplicate_keys_without_output(self):
        with TemporaryDirectory() as temp:
            p = Path(temp) / "preview.json"
            for name, fixture in (
                ("eye_composition_preview.py", "eye-composition-speaking-friendly.synthetic.json"),
                ("expression_director_preview.py", "expression-director.synthetic.json"),
            ):
                raw = (FIXTURES / fixture).read_text(encoding="utf-8")
                p.write_text(raw.replace('"schema_version":', '"schema_version":"fake","schema_version":', 1))
                run = subprocess.run([sys.executable, str(ROOT / "scripts" / name), "--input", str(p)],
                                     capture_output=True, text=True, timeout=15)
                self.assertEqual(run.returncode, 2)
                self.assertEqual(run.stdout, "")
                self.assertIn("no output emitted", run.stderr)


if __name__ == "__main__":
    unittest.main()
