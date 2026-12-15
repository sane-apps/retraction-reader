#!/usr/bin/env python3
"""Break down quote checks for a reverse-mode live run (offline; uses the HTTP cache).

exact      = word for word in the paragraph the model named
near       = >=90% of the quote matches the named paragraph in one run (citation-marker formatting, ellipsis)
other_para = word for word, but in a different paragraph of the same paper (wrong paragraph id)
not_found  = none of the above
"""
import difflib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from retraction_reader.corpus import citing_papers, target_work  # noqa: E402
from retraction_reader.corpus_cli import _norm, _pid, paragraph_texts, quote_ok  # noqa: E402
from retraction_reader.net import Fetcher  # noqa: E402


def classify(quote, pid, texts):
    t = texts.get(pid, "")
    if quote_ok(quote, t):
        return "exact"
    q, nt = _norm(quote), _norm(t)
    if q and nt:
        m = difflib.SequenceMatcher(None, q, nt, autojunk=False).find_longest_match(0, len(q), 0, len(nt))
        if m.size >= 0.9 * len(q):
            return "near"
    paper = pid.split("-")[0]
    if any(quote_ok(quote, v) for k, v in texts.items() if k.startswith(paper + "-")):
        return "other_para"
    return "not_found"


def main():
    run = Path(sys.argv[1] if len(sys.argv) > 1 else "results/audit-16609730")
    f = Fetcher(".cache", offline=True)
    w = target_work("16609730", f)
    texts = paragraph_texts(citing_papers(w, f, 60, 3_500_000, False, log=lambda *a: None))
    res = json.loads((run / "results.json").read_text())
    if "baseline" not in res:
        res["baseline"] = json.loads((run / "results_single_call.json").read_text())["baseline"]
    out = {}
    for mode in ("long", "baseline"):
        rep = res[mode]["report"]
        items = rep["papers"] if mode == "long" else list(rep.values())
        counts = {"exact": 0, "near": 0, "other_para": 0, "not_found": 0}
        for x in items:
            for c in x.get("citations", []):
                counts[classify(c["quote"], _pid(c["paragraph_id"], x["paper_id"]), texts)] += 1
        out[mode] = counts
        print(mode, counts)
    (run / "quote_audit.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
