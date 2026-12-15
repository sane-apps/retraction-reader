#!/usr/bin/env python3
"""Print the live-run result summary and write a shareable card (media/results-card.html).

usage: python3 scripts/summary.py [results/audit-16609730] [--calls]
Reads results.json, plan.json and calls.jsonl written by a --live run. No network, no model calls.
"""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(run: Path):
    res = json.loads((run / "results.json").read_text())
    if "baseline" not in res and (run / "results_single_call.json").exists():
        # the long-context follow-up run was --mode long; the baseline lives in the earlier results file
        res["baseline"] = json.loads((run / "results_single_call.json").read_text())["baseline"]
    plan = json.loads((run / "plan.json").read_text())
    calls = [json.loads(x) for x in (run / "calls.jsonl").read_text().splitlines() if x.strip()]
    return res, plan, calls


def rows(res, plan, calls):
    ok = [c for c in calls if c.get("status") == 200]
    long_c = [c for c in ok if c["label"].startswith("long")]
    base_c = [c for c in ok if c["label"].startswith("baseline")]

    def side(m, cs):
        t = res[m]["score"]["totals"]
        tin = sum(c["prompt_tokens"] or 0 for c in cs)
        tout = sum(c["completion_tokens"] or 0 for c in cs)
        usd = sum(c["cost_usd_at_assumed_list_price"] for c in cs)
        secs = sum(c["seconds"] for c in cs)
        o = t["overall"]
        return {
            "Model calls": f"{len(cs)}",
            "Input tokens (actual)": f"{tin:,}",
            "Output tokens incl. reasoning": f"{tout:,}",
            "Citing paragraphs found (of {})".format(t["paragraphs_truth"]):
                f"{t['paragraphs_found']} ({t['recall']:.0%})",
            "Papers with every citing paragraph found": f"{t['papers_full_recall']} of {t['papers']}",
            "Quotes that are word for word": f"{t['quotes_verbatim']} of {t['quotes']}",
            "Papers judged to rely on it (substantive)": f"{o.get('substantive', 0)}",
            "Papers judged passing / aware / not found": f"{o.get('passing', 0)} / {o.get('aware', 0)} / "
                                                         f"{o.get('not_cited_in_text', 0) + o.get('missing', 0)}",
            "Papers that acknowledge the problem somewhere": f"{t['acknowledges_anywhere']} "
                                                             f"({t['acknowledgement_quotes_verbatim']} quote-checked)",
            "Model time (sum of calls)": f"{secs:,.0f} s",
            "Cost at $0.10 / $0.50 per 1M tokens": f"${usd:.4f}",
        }

    return side("long", long_c), side("baseline", base_c)


def main(argv):
    run = Path(argv[1]) if len(argv) > 1 and not argv[1].startswith("--") else ROOT / "results/audit-16609730"
    res, plan, calls = load(run)
    long_r, base_r = rows(res, plan, calls)
    n = len(plan["citing_papers"])
    print(f"Retraction Reader, live run on SubQ Savant 1.4: retracted XMRV paper (PMID {plan['retracted_work']['pmid']}) vs {n} citing papers\n")
    w = max(map(len, long_r)) + 2
    print(f"{'':{w}}{'Long context':>22}{'Retrieval baseline':>22}")
    for k in long_r:
        print(f"{k:{w}}{long_r[k]:>22}{base_r[k]:>22}")
    if "--calls" in argv:
        print("\nEvery call:")
        for c in calls:
            print(json.dumps(c))

    md = ["| | Long context | Retrieval baseline |", "|---|---|---|"]
    md += [f"| {k} | {long_r[k]} | {base_r[k]} |" for k in long_r]
    (run / "results_table.md").write_text("\n".join(md) + "\n")

    body = "".join(f"<tr><th>{html.escape(k)}</th><td>{html.escape(long_r[k])}</td><td>{html.escape(base_r[k])}</td></tr>"
                   for k in long_r)
    card = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Retraction Reader results</title><style>
body{{margin:0;width:1200px;background:#0f1115;color:#e8e8e8;font:18px/1.4 -apple-system,Helvetica,Arial,sans-serif}}
.wrap{{width:1120px;padding:40px}} h1{{font-size:34px;margin:0 0 6px}} p{{color:#a9b0bb;margin:0 0 22px;font-size:19px}}
table{{border-collapse:collapse;width:100%}} th,td{{padding:9px 14px;border-bottom:1px solid #262b33;text-align:left}}
thead th{{color:#a9b0bb;font-weight:600}} td{{font-family:Menlo,monospace;font-size:17px}}
td:nth-child(2){{color:#7ee2a8}} .foot{{margin-top:18px;font-size:15px;color:#7d8590}}
</style></head><body><div class="wrap">
<h1>Retraction Reader &middot; built with SubQ Savant</h1>
<p>A retracted 2006 virus paper and {n} open-access papers that cite it. Long context: everything in one call.
Baseline: the usual retrieval setup, top chunks per paper, same model, same instructions.
Scored against PubMed Central's own citation tags.</p>
<table><thead><tr><th></th><th>Long context</th><th>Retrieval baseline</th></tr></thead><tbody>{body}</tbody></table>
<div class="foot">Real API run, 15 Dec 2026. Token counts from the API's usage field. Quotes checked word for word against the paragraph the model named.<br>
Honest note: the first long-context call reported on only 10 of the 60 papers and stopped. Six follow-up calls, each again with all 60 papers (852K tokens), asked for the rest.
The retriever never showed the model 45 of the 112 citing paragraphs.</div>
</div></body></html>"""
    media = ROOT / "media"
    media.mkdir(exist_ok=True)
    (media / "results-card.html").write_text(card)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
