"""End-to-end dry run on a small made-up paper, fully offline (seeded HTTP cache).

Checks: retraction is detected, the long-context prompt contains the whole paper and the
dossier, the baseline is built, costs are priced, and no network or model call happens.
Run: python3 -m unittest discover -s tests -v
"""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from retraction_reader import cli
from retraction_reader.net import Fetcher, q
from retraction_reader.retractions import CROSSREF, EPMC, epmc_search_url

FIX = Path(__file__).parent / "fixtures"


def seed(cache: Path):
    f = Fetcher(cache)

    def put(url, body):
        f._path(url).write_text(json.dumps({"url": url, "body": None if body is None else json.dumps(body) if not isinstance(body, str) else body}))

    ordinary1 = {"pmid": "101", "title": "Ordinary one", "pubTypeList": {"pubType": ["Journal Article"]}}
    ordinary3 = {"pmid": "103", "title": "Ordinary three", "pubTypeList": {"pubType": ["Journal Article"]}}
    retracted = {
        "pmid": "102", "pmcid": "PMC9000002", "isOpenAccess": "Y", "license": "cc by",
        "title": "Glowing mice cure everything", "pubYear": "2010",
        "pubTypeList": {"pubType": ["Retracted Publication", "Journal Article"]},
        "commentCorrectionList": {"commentCorrection": [{"type": "Retraction in", "id": "202"}]},
    }
    # One batched Europe PMC lookup for all three references.
    put(epmc_search_url("(EXT_ID:101 OR EXT_ID:102 OR EXT_ID:103) AND SRC:MED", 100),
        {"resultList": {"result": [ordinary1, retracted, ordinary3]}})
    put(f"{CROSSREF}/{q('10.9999/ok.1')}", {"message": {"DOI": "10.9999/ok.1"}})
    put(f"{CROSSREF}/{q('10.9999/ok.3')}", {"message": {"DOI": "10.9999/ok.3"}})
    put(f"{CROSSREF}/{q('10.9999/bad.2')}", {"message": {"DOI": "10.9999/bad.2", "updated-by": [
        {"DOI": "10.9999/notice.2", "type": "retraction", "source": "retraction-watch",
         "updated": {"date-parts": [[2012, 5, 1]]}}]}})
    put(epmc_search_url("EXT_ID:202 AND SRC:MED"), {"resultList": {"result": [
        {"pmid": "202", "title": "Retraction: Glowing mice cure everything",
         "abstractText": "The authors retract this article because the mice were contaminated."}]}})
    put(f"{EPMC}/PMC9000002/fullTextXML", (FIX / "retracted.xml").read_text())


class DryRunTest(unittest.TestCase):
    def test_dry_run_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache, out = Path(tmp) / "cache", Path(tmp) / "out"
            seed(cache)
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli.main([str(FIX / "citing.xml"), "--dry-run", "--offline",
                               "--cache", str(cache), "--out", str(out), "--top-k", "2", "--top-k-work", "1", "--chunk-tokens", "60"])
            text = buf.getvalue()
            self.assertEqual(rc, 0, text)
            self.assertIn("DRY RUN: nothing was sent", text)
            self.assertIn("network calls this run: 0", text)

            plan = json.loads((out / "plan.json").read_text())
            self.assertEqual([w["reference_label"] for w in plan["retracted_works"]], ["2"])
            w = plan["retracted_works"][0]
            self.assertEqual(w["retraction_date"], "2012-05-01")
            self.assertTrue(any("Retraction Watch" in e for e in w["evidence"]))
            # Ground truth from <xref> tags, including the "1-3" range that only tags its ends.
            self.assertEqual(w["cited_in_paragraphs"], ["P002", "P003", "P004"])

            long_msgs = json.loads((out / "prompt_long.json").read_text())
            user = long_msgs[1]["content"]
            self.assertIn("mice were contaminated", user)          # retraction notice
            self.assertIn("We injected 40 mice", user)              # retracted paper's own text
            self.assertIn("contamination in our own lab", user)     # far-away awareness paragraph
            self.assertNotIn("retraction-forward", user)            # PMC metadata must not leak

            self.assertGreater(plan["long_context"]["input_tokens_est"], 100)
            self.assertGreater(plan["long_context"]["ceiling_usd"], plan["long_context"]["expected_usd"])
            self.assertLess(plan["long_context"]["ceiling_usd"], 1.0)
            r = plan["baseline"]["retrieval"]["RW1"]
            self.assertIsNotNone(r["retrieval_recall"])
            self.assertEqual(plan["baseline"]["calls"], 1)

    def test_live_refuses_over_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache, out = Path(tmp) / "cache", Path(tmp) / "out"
            seed(cache)
            with redirect_stdout(io.StringIO()):
                rc = cli.main([str(FIX / "citing.xml"), "--live", "--max-cost", "0.000001", "--offline",
                               "--cache", str(cache), "--out", str(out)])
            self.assertEqual(rc, 2)  # refused before any API call


if __name__ == "__main__":
    unittest.main()
