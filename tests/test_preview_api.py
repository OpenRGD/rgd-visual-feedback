"""The checkout and packaged facade share this finite owner timeline wrapper."""
import json
from copy import deepcopy
from pathlib import Path
import unittest

from rgd_visual.expression_director import ExpressionDirector
from rgd_visual.expression_packs import load_pack
from rgd_visual.preview_api import MAX_STEPS, load_timeline, run_timeline

ROOT = Path(__file__).resolve().parents[1]


class PreviewAPI(unittest.TestCase):
    def test_matches_existing_director_without_mutating_inputs(self):
        pack = load_pack(ROOT / "packs/eyes/core-v0.1.json")
        frames = load_timeline(ROOT / "examples/expressions/expression-director.synthetic.json")
        before = deepcopy(frames)
        engine = ExpressionDirector(pack, robot_id=frames[0]["composition"]["robot_id"],
                                    session_id=frames[0]["session_id"])
        expected = [engine.step(f) for f in frames]
        self.assertEqual(run_timeline(pack, frames), expected)
        self.assertEqual(run_timeline(pack, frames, frame_index=3), expected[3]["composition"])
        self.assertEqual(frames, before)
        for bad in (None, [], frames * MAX_STEPS):
            with self.assertRaises(ValueError):
                run_timeline(pack, bad)
        for bad in (-1, len(frames), True):
            with self.assertRaises(ValueError):
                run_timeline(pack, frames, frame_index=bad)

    def test_live_input_is_not_admitted(self):
        pack = load_pack(ROOT / "packs/eyes/core-v0.1.json")
        frames = load_timeline(ROOT / "examples/expressions/expression-director.synthetic.json")
        frames[-1]["composition"]["source_kind"] = "live"
        with self.assertRaises(ValueError):
            run_timeline(pack, frames)
