"""retraction-reader: how does a paper use the retracted work it cites?

Dry run (default) builds every prompt, counts tokens and prices the run. Nothing is sent
to the model unless you pass --live.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import baseline as bl
from .net import Fetcher
from .paper import load_paper
from .prompts import build_long_context
from .retractions import cited_fulltexts, find_retracted
from .subq import build_payload, call, parse_reply
from .tokens import PRICE_IN, PRICE_OUT, SAFETY, cost, messages_tokens

EXPECTED_OUT = 4000  # typical output incl. reasoning at effort=low for a short JSON report


def _norm(s: str) -> str:
    return " ".join(s.lower().replace("–", "-").split())


def score(result: dict, paper, works) -> dict:
    """Compare a model report with the PMC citation tags, and check quotes are verbatim."""
    paras = {p.pid: p for p in paper.paragraphs}
    out = {}
    for w in works:
        rep = next((r for r in result.get("retracted_works", []) if r.get("work_id") == w.work_id), None)
        truth = set(paper.cited_in(w.ref.ref_id)) if paper.has_ground_truth else None
        found = {c["paragraph_id"] for c in (rep or {}).get("citations", [])}
        quotes_ok = sum(
            1 for c in (rep or {}).get("citations", [])
            if c["paragraph_id"] in paras and _norm(c["quote"])[:80] in _norm(paras[c["paragraph_id"]].text)
        )
        out[w.work_id] = {
            "overall": (rep or {}).get("overall"),
            "citations_reported": len((rep or {}).get("citations", [])),
            "quotes_verbatim": quotes_ok,
            "ground_truth_paragraphs": sorted(truth) if truth is not None else None,
            "paragraphs_found": sorted(found),
            "recall": (len(found & truth) / len(truth)) if truth else None,
        }
    return out


def plan(paper, works, args, cited=None) -> dict:
    long_msgs = build_long_context(paper, works, cited)
    long_in = messages_tokens(long_msgs)
    base_calls = bl.build_baseline(paper, works, k_paper=args.top_k, k_work=args.top_k_work, chunk_tokens=args.chunk_tokens)
    base_in = [messages_tokens(m) for _, m, _ in base_calls]

    retrieval = {}
    for w, _, got in base_calls:
        truth = set(paper.cited_in(w.ref.ref_id)) if paper.has_ground_truth else None
        seen = {pid for c in got for pid in c.paragraph_ids}
        retrieval[w.work_id] = {
            "reference": w.ref.label,
            "ground_truth_paragraphs": sorted(truth) if truth is not None else None,
            "retrieved_paper_paragraphs": sorted(seen & truth) if truth is not None else None,
            "retrieval_recall": (len(seen & truth) / len(truth)) if truth else None,
            "retrieved_chunks": [f"{c.cid}:{c.origin}" for c in got],
        }

    def price(tokens_in: int, n_calls: int):
        return {
            "input_tokens_est": tokens_in,
            "calls": n_calls,
            "expected_usd": round(cost(tokens_in, EXPECTED_OUT * n_calls) * SAFETY, 4),
            "ceiling_usd": round(cost(tokens_in, args.max_tokens * n_calls) * SAFETY, 4),
        }

    return {
        "paper": {"source": paper.source, "title": paper.title, "year": paper.year, "doi": paper.doi,
                  "paragraphs": len(paper.paragraphs), "references": len(paper.references),
                  "has_ground_truth": paper.has_ground_truth,
                  "other_cited_fulltexts_loaded": [r.label for r, _ in (cited or [])]},
        "retracted_works": [{
            "work_id": w.work_id, "reference_label": w.ref.label, "title": w.title, "doi": w.doi,
            "retraction_date": w.retraction_date, "evidence": w.evidence,
            "notice": w.notice_source, "text": w.full_text_source, "license": w.license,
            "cited_in_paragraphs": paper.cited_in(w.ref.ref_id) if paper.has_ground_truth else None,
        } for w in works],
        "pricing": {"model": "subq-savant-1.4", "usd_per_1M_in": PRICE_IN, "usd_per_1M_out": PRICE_OUT,
                    "safety_margin": SAFETY, "expected_output_tokens_per_call": EXPECTED_OUT,
                    "max_tokens_per_call": args.max_tokens},
        "long_context": price(long_in, 1),
        "baseline": {**price(sum(base_in), len(base_calls)), "top_k_paper": args.top_k, "top_k_work": args.top_k_work,
                     "chunk_tokens": args.chunk_tokens, "per_call_input_tokens_est": base_in,
                     "retrieval": retrieval},
        "_messages": {"long": long_msgs, "baseline": {w.work_id: m for w, m, _ in base_calls}},
    }


def print_plan(p: dict, mode: str):
    pp = p["paper"]
    print(f"\nPaper: {pp['title']} ({pp['year']}) {pp['doi']}")
    print(f"  {pp['paragraphs']} paragraphs, {pp['references']} references")
    print(f"\nRetracted works cited: {len(p['retracted_works'])}")
    for w in p["retracted_works"]:
        print(f"  {w['work_id']} = ref [{w['reference_label']}] {w['title'][:90]}")
        print(f"      retracted {w['retraction_date'] or '?'}; flagged by {'; '.join(w['evidence'])}")
        print(f"      notice: {w['notice']}; paper text: {w['text']}")
        if w["cited_in_paragraphs"] is not None:
            print(f"      cited in paragraphs (PMC tags, hidden from the model): {', '.join(w['cited_in_paragraphs'])}")
    if mode in ("long", "both"):
        lc = p["long_context"]
        extra = f" + {len(pp['other_cited_fulltexts_loaded'])} other cited full texts" if pp["other_cited_fulltexts_loaded"] else ""
        print(f"\nLONG CONTEXT (one Savant call, whole paper + every dossier{extra}):")
        print(f"  input ~{lc['input_tokens_est']:,} tokens (estimate, ~4 chars/token)")
        print(f"  cost: expected ${lc['expected_usd']:.4f}, ceiling ${lc['ceiling_usd']:.4f}")
    if mode in ("baseline", "both"):
        b = p["baseline"]
        print(f"\nRETRIEVAL BASELINE (top-{b['top_k_paper']} citing-paper + top-{b['top_k_work']} retracted-work chunks of ~{b['chunk_tokens']} tokens, one call per work):")
        print(f"  input ~{b['input_tokens_est']:,} tokens over {b['calls']} calls")
        print(f"  cost: expected ${b['expected_usd']:.4f}, ceiling ${b['ceiling_usd']:.4f}")
        for wid, r in b["retrieval"].items():
            if r["retrieval_recall"] is not None:
                print(f"  {wid}: retriever handed over {len(r['retrieved_paper_paragraphs'])}/{len(r['ground_truth_paragraphs'])}"
                      f" citing paragraphs (recall {r['retrieval_recall']:.0%})"
                      f" -> missing {', '.join(sorted(set(r['ground_truth_paragraphs']) - set(r['retrieved_paper_paragraphs']))) or 'none'}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="retraction-reader", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paper", nargs="?", help="PMCID (e.g. PMC4700873), JATS .xml, .pdf, or .txt")
    ap.add_argument("--audit-retracted", metavar="PMID",
                    help="reverse mode: one retracted paper vs every open-access paper citing it, in one call")
    ap.add_argument("--max-papers", type=int, default=60, help="reverse mode: most citing papers to load")
    ap.add_argument("--after-retraction-only", action="store_true",
                    help="reverse mode: only papers published after the retraction year")
    ap.add_argument("--mode", choices=["long", "baseline", "both"], default="both")
    ap.add_argument("--live", action="store_true", help="actually call SubQ Savant (costs money)")
    ap.add_argument("--dry-run", action="store_true", help="default; build prompts and price them only")
    ap.add_argument("--max-cost", type=float, default=1.00, help="refuse a live run whose cost ceiling exceeds this (USD)")
    ap.add_argument("--with-cited-fulltext", action="store_true",
                    help="long mode: also load the full text of every other open-access reference")
    ap.add_argument("--context-budget", type=int, default=3_500_000,
                    help="token budget for --with-cited-fulltext (Savant's window is 4M)")
    ap.add_argument("--effort", choices=["low", "high", "max"], default="low")
    ap.add_argument("--max-tokens", type=int, default=20000)
    ap.add_argument("--top-k", type=int, default=6, help="baseline: chunks retrieved from the citing paper")
    ap.add_argument("--top-k-work", type=int, default=4, help="baseline: chunks retrieved from each retracted work")
    ap.add_argument("--chunk-tokens", type=int, default=400)
    ap.add_argument("--resume", action="store_true", help="reverse mode: reuse raw responses already saved in --out instead of re-sending those calls")
    ap.add_argument("--fill-missing", type=int, default=0, metavar="N",
                    help="reverse mode: if the long-context reply skips papers, re-ask for them N at a time (same full context)")
    ap.add_argument("--workers", type=int, default=4, help="reverse mode: baseline calls in flight at once (SubQ allows 10)")
    ap.add_argument("--out", default="out", help="output folder")
    ap.add_argument("--cache", default=".cache", help="HTTP cache folder")
    ap.add_argument("--offline", action="store_true", help="use only the cache, no network")
    args = ap.parse_args(argv)
    if args.live and args.dry_run:
        ap.error("--live and --dry-run are opposites")

    if bool(args.paper) == bool(args.audit_retracted):
        ap.error("give either a paper or --audit-retracted PMID")
    f = Fetcher(args.cache, offline=args.offline)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    if args.audit_retracted:
        from .corpus_cli import run_corpus
        return run_corpus(args, f, out)
    print(f"Loading {args.paper} ...")
    paper = load_paper(args.paper, f)
    print("Checking references against Crossref (Retraction Watch data) and Europe PMC ...")
    works = find_retracted(paper, f)
    if not works:
        print("No retracted references found. Nothing to check.")
        return 0
    cited = cited_fulltexts(paper, works, f, args.context_budget) if args.with_cited_fulltext else None
    p = plan(paper, works, args, cited)
    msgs = p.pop("_messages")
    (out / "prompt_long.json").write_text(json.dumps(msgs["long"], indent=1, ensure_ascii=False))
    (out / "prompt_baseline.json").write_text(json.dumps(msgs["baseline"], indent=1, ensure_ascii=False))
    (out / "plan.json").write_text(json.dumps(p, indent=1, ensure_ascii=False))
    print_plan(p, args.mode)
    print(f"\nPrompts and plan saved in {out}/ (network calls this run: {f.network_calls})")

    if not args.live:
        print("\nDRY RUN: nothing was sent to SubQ. Add --live to run it.")
        return 0

    ceiling = (p["long_context"]["ceiling_usd"] if args.mode in ("long", "both") else 0) + \
              (p["baseline"]["ceiling_usd"] if args.mode in ("baseline", "both") else 0)
    if ceiling > args.max_cost:
        print(f"\nREFUSED: cost ceiling ${ceiling:.4f} is above --max-cost ${args.max_cost:.2f}.")
        return 2
    import retraction_reader.subq as sq
    sq.CALL_LOG = out / "calls.jsonl"
    results, spent = {}, 0.0
    if args.mode in ("long", "both"):
        resp, dt = call(build_payload(msgs["long"], args.max_tokens, args.effort), timeout=1200, label="long")
        (out / "raw_long.json").write_text(json.dumps(resp, indent=1))
        u = resp.get("usage", {})
        spent += cost(u.get("prompt_tokens", 0), u.get("completion_tokens", 0))
        rep = parse_reply(resp)
        results["long"] = {"report": rep, "usage": u, "seconds": round(dt, 1), "score": score(rep, paper, works)}
    if args.mode in ("baseline", "both"):
        merged, usage, secs = {"retracted_works": []}, [], 0.0
        for wid, m in msgs["baseline"].items():
            resp, dt = call(build_payload(m, args.max_tokens, args.effort), label=f"baseline-{wid}")
            (out / f"raw_baseline_{wid}.json").write_text(json.dumps(resp, indent=1))
            u = resp.get("usage", {})
            usage.append(u)
            secs += dt
            spent += cost(u.get("prompt_tokens", 0), u.get("completion_tokens", 0))
            merged["retracted_works"] += [r for r in parse_reply(resp).get("retracted_works", []) if r.get("work_id") == wid]
        results["baseline"] = {"report": merged, "usage": usage, "seconds": round(secs, 1), "score": score(merged, paper, works)}
    results["actual_cost_usd"] = round(spent, 5)
    (out / "results.json").write_text(json.dumps(results, indent=1, ensure_ascii=False))
    for mode, r in results.items():
        if mode == "actual_cost_usd":
            continue
        print(f"\n{mode.upper()} ({r['seconds']}s):")
        for wid, s in r["score"].items():
            rec = f"{s['recall']:.0%}" if s["recall"] is not None else "n/a"
            print(f"  {wid}: overall={s['overall']} citations={s['citations_reported']} "
                  f"verbatim quotes={s['quotes_verbatim']} recall vs PMC tags={rec}")
    print(f"\nActual cost from usage: ${spent:.5f}. Full results: {out}/results.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
