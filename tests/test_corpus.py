"""Reverse mode pieces, offline: corpus prompt, schema shape and ground truth."""
import unittest
from pathlib import Path

from retraction_reader.corpus import corpus_schema, ground_truth, render_corpus
from retraction_reader.paper import parse_jats
from retraction_reader.retractions import RetractedWork

FIX = Path(__file__).parent / "fixtures"


class CorpusTest(unittest.TestCase):
    def test_corpus_prompt(self):
        p = parse_jats((FIX / "citing.xml").read_text(), source="PMC1")
        rid = "R2"
        work = RetractedWork("RW1", p.ref_by_id()[rid], "Glowing mice cure everything", "2010",
                             "10.9999/bad.2", "102", "2012-05-01", ["Crossref/Retraction Watch: retraction"],
                             notice_text="Retracted: contaminated mice.", full_text="We injected 40 mice.")
        papers = [(p, rid), (p, rid)]
        msgs = render_corpus(work, papers)
        user = msgs[1]["content"]
        self.assertIn('<citing_paper id="D01"', user)
        self.assertIn('<citing_paper id="D02"', user)
        self.assertIn("[D02-P003 | Introduction]", user)
        self.assertIn("contaminated mice", user)
        self.assertEqual(ground_truth(papers)["D01"], ["D01-P002", "D01-P003", "D01-P004"])

        s = corpus_schema()
        item = s["properties"]["papers"]["items"]
        self.assertIn("paper_id", item["required"])
        self.assertNotIn("work_id", item["required"])
        self.assertEqual(set(item["required"]), set(item["properties"]))  # SubQ strict mode rule


class ScoreTest(unittest.TestCase):
    def test_score_corpus(self):
        from retraction_reader.corpus_cli import quote_ok, score_corpus
        from retraction_reader.subq import is_billing_error
        texts = {"D01-P002": "XMRV was found in 40% of tumours [19].", "D01-P003": "We used the published protocol."}
        truth = {"D01": ["D01-P002", "D01-P003"], "D02": ["D02-P001"]}
        reports = {"D01": {"overall": "substantive", "acknowledges_problem_anywhere": False,
                           "citations": [{"paragraph_id": "D01-P002", "quote": "XMRV was found in 40% of tumours [19]"},
                                         {"paragraph_id": "P003", "quote": "we used the invented protocol"}]}}
        s = score_corpus(reports, truth, texts)["totals"]
        self.assertEqual((s["paragraphs_found"], s["paragraphs_truth"]), (2, 3))
        self.assertEqual((s["quotes_verbatim"], s["quotes"]), (1, 2))
        self.assertEqual(s["overall"], {"substantive": 1, "missing": 1})
        self.assertTrue(quote_ok("XMRV was found ... tumours", texts["D01-P002"]))
        self.assertFalse(quote_ok("", texts["D01-P002"]))
        self.assertTrue(is_billing_error(402, "{}"))
        self.assertTrue(is_billing_error(403, '{"code":"insufficient_credits"}'))
        self.assertFalse(is_billing_error(429, "rate_limit_exceeded"))
        from retraction_reader.corpus_cli import _pid
        self.assertEqual(_pid("[D07-P012 | Discussion]", "D01"), "D07-P012")
        self.assertEqual(_pid("P012", "D03"), "D03-P012")
        self.assertTrue(quote_ok("the ‘pan-viral microarray’", "The 'pan-viral microarray' not only"))


if __name__ == "__main__":
    unittest.main()
