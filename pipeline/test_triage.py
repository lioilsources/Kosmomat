"""Tests for the triage step and the shared LLM helpers; no network, the model is a fake."""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import triage  # noqa: E402
from llm import reply_json  # noqa: E402

KNOWN = {"theory.mond", "obs.flat-rotation-curves"}


class ReplyJSON(unittest.TestCase):
    def test_last_object_after_reasoning(self):
        self.assertEqual(reply_json('<think>{"kind": "ignore"}</think>\n{"kind": "update"}'), {"kind": "update"})
        self.assertEqual(reply_json('I would say {"a": {"b": 1}} done'), {"a": {"b": 1}})
        self.assertIsNone(reply_json("no json here"))

    def test_latex_in_strings(self):
        # What a model writes: LaTeX backslashes unescaped next to real JSON escapes.
        reply = r'{"text": "\log M, H1$\times$L1, \underline{a}, \nu, \"q\", a\\b, \u00e9"}'
        self.assertEqual(reply_json(reply)["text"], r'\log M, H1$\times$L1, \underline{a}, \nu, "q", a\b, é')


class Triage(unittest.TestCase):
    def test_parse(self):
        p = lambda s: triage.parse_reply(s, KNOWN)
        self.assertEqual(p('{"kind": "Update", "node_ids": ["theory.mond"], "reason": "r"}')[:2], ("update", ["theory.mond"]))
        # unknown ids dropped; update without ids still reaches a person as "new"
        kind, ids, reason = p('{"kind": "update", "node_ids": ["theory.tired-light"], "reason": "r"}')
        self.assertEqual((kind, ids), ("new", []))
        self.assertIn("theory.tired-light", reason)
        self.assertEqual(p('{"kind": "ignore", "node_ids": []}')[:2], ("ignore", []))
        self.assertEqual(p("garbage")[0], "new")
        self.assertEqual(p('{"kind": "update", "node_ids": "theory.mond"}')[0], "new")  # not a list
        self.assertEqual(p('{"kind": "update", "node_ids": ["theory.mond", "theory.mond"]}')[1], ["theory.mond"])

    def test_prompt_has_catalog_and_paper(self):
        seen = []

        def chat(msgs):
            seen.append(msgs)
            return '{"kind": "ignore", "node_ids": [], "reason": "x"}'

        nodes = [{"id": "theory.mond", "type": "theory", "status": "contested", "title": "MOND", "summary": "Gravity changes."}]
        c = triage.triage_work({"work": 7, "title": "Wide binaries", "year": 2024, "categories": ["astro-ph.GA"],
                                "abstract": "We test MOND."}, triage.catalog_message(nodes), KNOWN, chat, "fake")
        self.assertEqual(c, {"work": 7, "kind": "ignore", "node_ids": [], "reason": "x", "model": "fake/triage-v1"})
        self.assertIn("- theory.mond (theory, contested): MOND — Gravity changes.", seen[0][0]["content"])
        self.assertIn("Wide binaries", seen[0][1]["content"])
        self.assertIn("astro-ph.GA", seen[0][1]["content"])

    def test_run_resumes(self):
        with tempfile.TemporaryDirectory() as d:
            works, nodes, out = (os.path.join(d, n) for n in ("w.jsonl", "n.json", "c.jsonl"))
            with open(nodes, "w") as f:
                json.dump([{"id": "theory.mond", "type": "theory", "title": "MOND", "summary": "s"}], f)
            with open(works, "w") as f:
                for i in (1, 2, 3):
                    f.write(json.dumps({"work": i, "title": f"t{i}", "abstract": "a"}) + "\n")
            with open(out, "w") as f:
                f.write(json.dumps({"work": 1, "kind": "ignore"}) + "\n")
            calls = []
            chat = lambda msgs: calls.append(1) or '{"kind": "update", "node_ids": ["theory.mond"], "reason": ""}'
            self.assertEqual(triage.run(works, nodes, out, chat, "fake", log=lambda *_: None), 2)
            self.assertEqual(len(calls), 2)
            with open(out) as f:
                self.assertEqual([json.loads(l)["work"] for l in f], [1, 2, 3])


if __name__ == "__main__":
    unittest.main()
