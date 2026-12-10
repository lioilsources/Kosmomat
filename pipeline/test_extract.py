"""Tests for the extract step; no network, the model is a fake."""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import extract  # noqa: E402

ABSTRACT = ("We measure the radius of the Martian core as 1830 ± 40 km using reflected  marsquake waves "
            "recorded by InSight. The core is therefore liquid and less dense than expected.")


class Check(unittest.TestCase):
    def test_spans_and_quantities(self):
        raw = [
            {"text": "The core radius is 1830 km.", "kind": "observation", "quantities": ["1830 ± 40 km", "1850 km"],
             "method": "seismology", "dataset": "InSight", "evidence_span": "radius of the Martian core as 1830 ± 40 km using reflected marsquake waves"},
            {"text": "Mars has a solid inner core.", "kind": "observation", "evidence_span": "a solid inner core"},
            {"text": "The core is liquid.", "kind": "conclusion", "evidence_span": "The core is therefore liquid"},
            {"text": "", "evidence_span": "x"},
            "nonsense",
        ]
        kept, dropped = extract.check_claims(raw, ABSTRACT)
        self.assertEqual([c["text"] for c in kept], ["The core radius is 1830 km.", "The core is liquid."])
        self.assertEqual(kept[0]["quantities"], ["1830 ± 40 km"])  # 1850 is not in the span
        self.assertEqual(kept[1]["kind"], "interpretation")  # unknown kind → the weaker reading
        reasons = [d["reason"] for d in dropped]
        self.assertIn("quantity not in span", reasons)
        self.assertIn("span not verbatim in abstract", reasons)
        self.assertEqual(len(dropped), 4)
        self.assertEqual(extract.check_claims("x", ABSTRACT), ([], [{"reason": "claims is not a list"}]))

    def test_run(self):
        reply = json.dumps({"claims": [{"text": "The core is liquid.", "kind": "interpretation",
                                        "evidence_span": "The core is therefore liquid"}]})
        with tempfile.TemporaryDirectory() as d:
            works, out = os.path.join(d, "w.jsonl"), os.path.join(d, "x", "c.jsonl")
            with open(works, "w") as f:
                f.write(json.dumps({"work": 1, "title": "Mars core", "abstract": ABSTRACT}) + "\n")
                f.write(json.dumps({"work": 2, "title": "No abstract", "abstract": ""}) + "\n")
                f.write(json.dumps({"work": 3, "title": "Bad", "abstract": ABSTRACT}) + "\n")
            replies = iter([reply, "sorry, no"])
            n = extract.run(works, out, lambda msgs: next(replies), "fake", log=lambda *_: None)
            self.assertEqual(n, 2)
            with open(out) as f:
                rows = [json.loads(l) for l in f]
            self.assertEqual(rows[0]["claims"][0]["kind"], "interpretation")
            self.assertEqual(rows[0]["model"], "fake/extract-v1")
            self.assertEqual(rows[1]["claims"], [])
            self.assertIn("unparsable", rows[1]["dropped"][0]["reason"])
            # resume: nothing left to do
            self.assertEqual(extract.run(works, out, lambda m: 1 / 0, "fake", log=lambda *_: None), 0)


if __name__ == "__main__":
    unittest.main()
