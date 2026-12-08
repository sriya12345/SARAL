"""Offline tests for paper-to-code mapping (no network, no API key).

Run from backend/:  python -m unittest tests.test_mapping -v
"""
import json
import os
import re
import tempfile
import unittest
from pathlib import Path

import fitz

from app.mapping import repo_loader
from app.mapping.code_parser import index_repo, read_source_lines
from app.mapping.llm import parse_json
from app.mapping.mapping_engine import clean_mappings, map_paper_to_code, shortlist, tokens

PY_FILE = '''
class Detector:
    """LMMSE detector for OTFS."""
    def __init__(self, noise_var):
        self.noise_var = noise_var

    def detect(self, y, H):
        """Linear MMSE estimate of the transmitted symbols."""
        return H

def build_channel(delays, dopplers):
    """Delay-Doppler channel matrix."""
    return delays
'''

NOTEBOOK = {
    "cells": [
        {"cell_type": "markdown", "source": ["# Results"]},
        {"cell_type": "code", "source": ["%matplotlib inline\n", "def plot_ber(snr, ber):\n", "    return snr\n"]},
    ]
}

MATLAB = """% Message passing detector
function x_hat = mp_detect(y, H, iters)
x_hat = y;
end
"""


class FakeLLM:
    """Answers the two prompts the pipeline sends, like Gemini would."""

    def __init__(self):
        self.prompts = []

    def generate_json(self, prompt):
        self.prompts.append(prompt)
        if "List the main steps" in prompt:
            return {
                "title": "Low-complexity OTFS detection",
                "steps": [
                    {"name": "Channel model", "description": "Delay-Doppler channel.", "section": "2", "keywords": ["channel", "delay", "doppler"]},
                    {"name": "LMMSE detection", "description": "Linear MMSE detector.", "section": "3", "keywords": ["lmmse", "detect"]},
                    {"name": "Message passing", "description": "MP detector.", "section": "3.2", "keywords": ["mp", "message"]},
                    {"name": "BER evaluation", "description": "Plot BER vs SNR.", "section": "4", "keywords": ["ber", "plot"]},
                    {"name": "Hardware deployment", "description": "Not in the code.", "section": "5", "keywords": ["fpga"]},
                ],
            }
        ids = dict(re.findall(r"^(C\d+) \| \w+ \| ([\w.]+) \|", prompt, re.M))
        by_name = {name: cid for cid, name in ids.items()}
        return {
            "mappings": [
                {"step_id": "S1", "matches": [{"symbol_id": by_name["build_channel"], "confidence": "high", "reason": "builds H"}]},
                {"step_id": "S2", "matches": [
                    {"symbol_id": by_name["Detector.detect"], "confidence": "HIGH", "reason": "LMMSE"},
                    {"symbol_id": "C999", "confidence": "high", "reason": "made-up id, must be dropped"},
                ]},
                {"step_id": "S3", "matches": [{"symbol_id": by_name["mp_detect"], "confidence": "medium", "reason": "MP"}]},
                {"step_id": "S4", "matches": [{"symbol_id": by_name["plot_ber"], "confidence": "weird", "reason": "plots"}]},
                {"step_id": "S99", "matches": []},
            ]
        }


def make_pdf(text):
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


class MappingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        (self.repo / "otfs").mkdir()
        (self.repo / "otfs" / "detectors.py").write_text(PY_FILE)
        (self.repo / "analysis.ipynb").write_text(json.dumps(NOTEBOOK))
        (self.repo / "mp_detect.m").write_text(MATLAB)
        (self.repo / "venv").mkdir()
        (self.repo / "venv" / "skip_me.py").write_text("def should_not_be_indexed(): pass\n")
        os.environ["SARAL_MAPPING_ALLOW_LOCAL"] = "1"

    def tearDown(self):
        self.tmp.cleanup()
        os.environ.pop("SARAL_MAPPING_ALLOW_LOCAL", None)

    def test_index_repo(self):
        symbols, files = index_repo(self.repo)
        names = {s.qualname: s for s in symbols}
        self.assertEqual(files, 3)  # venv/ skipped
        self.assertIn("Detector.detect", names)
        self.assertEqual(names["Detector.detect"].kind, "method")
        self.assertEqual(names["Detector"].doc, "LMMSE detector for OTFS.")
        self.assertIn("plot_ber", names)  # notebook cell parsed despite %matplotlib
        self.assertEqual(names["mp_detect"].doc, "Message passing detector")
        self.assertNotIn("should_not_be_indexed", names)

        # Line numbers point at the real definition
        d = names["Detector.detect"]
        self.assertIn("def detect", read_source_lines(self.repo / d.file)[d.line - 1])
        nb = names["plot_ber"]
        self.assertIn("def plot_ber", read_source_lines(self.repo / nb.file)[nb.line - 1])

    def test_full_pipeline(self):
        llm = FakeLLM()
        out = map_paper_to_code(make_pdf("OTFS LMMSE message passing"), str(self.repo), llm, "en")

        self.assertEqual(len(llm.prompts), 2)  # one call for steps, one for the mapping
        self.assertEqual([s["id"] for s in out["steps"]], ["S1", "S2", "S3", "S4", "S5"])
        self.assertEqual(out["stats"]["steps_mapped"], 4)
        self.assertEqual(out["mappings"]["S5"], [])  # nothing implements it: no guess
        self.assertEqual(len(out["mappings"]["S2"]), 1)  # C999 dropped
        self.assertEqual(out["mappings"]["S2"][0]["confidence"], "high")  # "HIGH" normalised
        self.assertEqual(out["mappings"]["S4"][0]["confidence"], "low")  # unknown value -> low
        self.assertNotIn("S99", out["mappings"])

        edges = out["flowchart"]["edges"]
        self.assertEqual(sum(e["type"] == "flow" for e in edges), 4)
        self.assertEqual(sum(e["type"] == "implements" for e in edges), 4)
        self.assertTrue(out["mermaid"].startswith("flowchart LR"))
        self.assertIn("S2 ==>", out["mermaid"])

    def test_hindi_prompts(self):
        llm = FakeLLM()
        map_paper_to_code(make_pdf("OTFS"), str(self.repo), llm, "hi")
        self.assertIn("Hindi", llm.prompts[0])
        self.assertIn("Hindi", llm.prompts[1])

    def test_rejects_bad_inputs(self):
        os.environ.pop("SARAL_MAPPING_ALLOW_LOCAL")
        with self.assertRaises(ValueError):
            repo_loader.load_repo(str(self.repo))  # local folders off by default
        with self.assertRaises(ValueError):
            repo_loader.load_repo("https://evil.example.com/owner/repo")
        with self.assertRaises(ValueError):
            repo_loader.get_repo_path("../../etc")
        with self.assertRaises(ValueError):
            repo_loader.resolve_inside(self.repo, "../outside.txt")
        with self.assertRaises(ValueError):
            map_paper_to_code(make_pdf(" "), "https://not-github.com/x/y", FakeLLM())

    def test_shortlist_prefers_matching_names(self):
        symbols, _ = index_repo(self.repo)
        steps = [{"name": "LMMSE detection", "description": "", "keywords": ["detect"]}]
        picked = shortlist(steps, symbols, per_step=1, cap=1)
        # "detection" matches the Detector class name, and "LMMSE" its docstring
        self.assertEqual(picked[0].qualname, "Detector")
        self.assertEqual(tokens("buildChannel_matrix"), {"build", "channel", "matrix"})
        self.assertEqual(tokens("detection detector detect"), {"detect"})

    def test_parse_json_tolerates_fences(self):
        self.assertEqual(parse_json('Here you go:\n```json\n{"a": 1}\n```'), {"a": 1})
        self.assertEqual(parse_json('Sure! {"a": [1, 2]} hope that helps'), {"a": [1, 2]})

    def test_clean_mappings_accepts_bare_list(self):
        symbols, _ = index_repo(self.repo)
        steps = [{"id": "S1"}]
        out = clean_mappings([{"step_id": "S1", "matches": [{"symbol_id": symbols[0].id}]}], steps, symbols)
        self.assertEqual(out["S1"][0]["confidence"], "low")


if __name__ == "__main__":
    unittest.main()
