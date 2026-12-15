"""CLI flow for reverse mode (--audit-retracted)."""
from __future__ import annotations

import dataclasses
import json
import re

from . import baseline as bl
from .corpus import citing_papers, corpus_schema, ground_truth, render_corpus, target_work
from .subq import build_payload, call, parse_reply
from .tokens import SAFETY, cost, messages_tokens

EXPECTED_OUT_PER_PAPER = 600


def run_corpus(args, f, out) -> int:
    print(f"Loading retracted work PMID {args.audit_retracted} ...")
    work = target_work(args.audit_retracted, f)
    print(f"  {work.title[:100]}\n  retracted {work.retraction_date}; flagged by {'; '.join(work.evidence)}")
    print("Finding open-access papers that cite it ...")
    papers = citing_papers(work, f, args.max_papers, args.context_budget, args.after_retraction_only)
    if not papers:
        print("No open-access citing papers with full text found.")
        return 0
    truth = ground_truth(papers)
    long_msgs = render_corpus(work, papers)
    long_in = messages_tokens(long_msgs)
    long_max = max(args.max_tokens, 1500 * len(papers))

    base = {}
    for i, (p, rid) in enumerate(papers, 1):
        w = dataclasses.replace(work, work_id=f"D{i:02d}", ref=p.ref_by_id()[rid])
        (_, msgs, got), = bl.build_baseline(p, [w], k_paper=args.top_k, k_work=args.top_k_work,
                                             chunk_tokens=args.chunk_tokens)
        seen = {f"D{i:02d}-{pid}" for c in got for pid in c.paragraph_ids}
        t = set(truth[f"D{i:02d}"])
        base[f"D{i:02d}"] = {"messages": msgs, "tokens": messages_tokens(msgs),
                             "truth": sorted(t), "missed": sorted(t - seen),
                             "recall": len(t & seen) / len(t) if t else None}
    base_in = sum(b["tokens"] for b in base.values())
    n = len(papers)
    tot_truth = sum(len(v) for v in truth.values())
    tot_missed = sum(len(b["missed"]) for b in base.values())
    plan = {
        "retracted_work": {"pmid": work.pmid, "doi": work.doi, "title": work.title,
                           "retraction_date": work.retraction_date, "evidence": work.evidence,
                           "notice": work.notice_source, "text": work.full_text_source},
        "citing_papers": [{"id": f"D{i:02d}", "source": p.source, "year": p.year, "title": p.title,
                           "reference_label": p.ref_by_id()[rid].label, "paragraphs": len(p.paragraphs),
                           "cited_in": truth[f"D{i:02d}"]} for i, (p, rid) in enumerate(papers, 1)],
        "long_context": {"input_tokens_est": long_in, "calls": 1, "max_tokens": long_max,
                         "expected_usd": round(cost(long_in, EXPECTED_OUT_PER_PAPER * n) * SAFETY, 4),
                         "ceiling_usd": round(cost(long_in, long_max) * SAFETY, 4)},
        "baseline": {"input_tokens_est": base_in, "calls": n,
                     "expected_usd": round(cost(base_in, 4000 * n) * SAFETY, 4),
                     "ceiling_usd": round(cost(base_in, args.max_tokens * n) * SAFETY, 4),
                     "citing_paragraphs_total": tot_truth, "citing_paragraphs_missed_by_retriever": tot_missed,
                     "per_paper": {k: {x: v[x] for x in ("truth", "missed", "recall")} for k, v in base.items()}},
    }
    (out / "plan.json").write_text(json.dumps(plan, indent=1, ensure_ascii=False))
    (out / "prompt_long.json").write_text(json.dumps(long_msgs, indent=1, ensure_ascii=False))
    (out / "prompt_baseline.json").write_text(json.dumps({k: v["messages"] for k, v in base.items()}, indent=1, ensure_ascii=False))

    lc, b = plan["long_context"], plan["baseline"]
    print(f"\nLONG CONTEXT: 1 Savant call with the retracted work + {n} full citing papers")
    print(f"  input ~{long_in:,} tokens (estimate); cost expected ${lc['expected_usd']:.4f}, ceiling ${lc['ceiling_usd']:.4f}")
    print(f"\nRETRIEVAL BASELINE: {n} calls (one per paper, top-{args.top_k} paper + top-{args.top_k_work} retracted-work chunks)")
    print(f"  input ~{base_in:,} tokens; cost expected ${b['expected_usd']:.4f}, ceiling ${b['ceiling_usd']:.4f}")
    print(f"  the retriever missed {tot_missed} of {tot_truth} paragraphs that cite the retracted work "
          f"({(tot_truth - tot_missed) / tot_truth:.0%} recall), in {sum(1 for v in base.values() if v['missed'])} of {n} papers")
    print(f"\nPrompts and plan saved in {out}/ (network calls this run: {f.network_calls})")
    if not args.live:
        print("\nDRY RUN: nothing was sent to SubQ. Add --live to run it.")
        return 0

    ceiling = (lc["ceiling_usd"] if args.mode in ("long", "both") else 0) + (b["ceiling_usd"] if args.mode in ("baseline", "both") else 0)
    if ceiling > args.max_cost:
        print(f"\nREFUSED: cost ceiling ${ceiling:.4f} is above --max-cost ${args.max_cost:.2f}.")
        return 2
    import retraction_reader.subq as sq
    sq.CALL_LOG = out / "calls.jsonl"
    texts = paragraph_texts(papers)
    results, spent = {}, 0.0
    if args.mode in ("long", "both"):
        raw = out / "raw_long.json"
        if args.resume and raw.exists():
            print(f"\nResuming: reusing the saved long-context response {raw} (no new call).", flush=True)
            resp, dt = json.loads(raw.read_text()), _logged_seconds(out, "long")
        else:
            print("\nSending the long-context call ...", flush=True)
            resp, dt = call(build_payload(long_msgs, long_max, args.effort, corpus_schema(), "corpus_report"),
                            timeout=3600, label="long")
            raw.write_text(json.dumps(resp, indent=1))
        u = resp.get("usage", {})
        spent += cost(u.get("prompt_tokens", 0), u.get("completion_tokens", 0))
        try:
            rep = parse_reply(resp)
        except (KeyError, TypeError, json.JSONDecodeError) as e:
            print(f"  long-context reply did not parse ({e}); finish_reason="
                  f"{(resp.get('choices') or [{}])[0].get('finish_reason')}")
            rep = {"papers": []}
        reports = {x.get("paper_id"): x for x in rep.get("papers", [])}
        calls_long, secs_long = 1, dt
        for rnd in (1, 2):
            missing = [k for k in sorted(truth) if k not in reports]
            if not (missing and args.fill_missing):
                break
            # The model sometimes stops early on a 60-paper report. Same full context, narrower ask.
            groups = [missing[i:i + args.fill_missing] for i in range(0, len(missing), args.fill_missing)]
            print(f"  round {rnd}: {len(missing)} of {len(truth)} papers have no report; asking in {len(groups)} "
                  f"follow-up call(s), each with the full context", flush=True)
            for g in groups:
                tag = f"{g[0]}-{g[-1]}_r{rnd}"
                rawf = out / f"raw_long_fill_{tag}.json"
                if args.resume and rawf.exists():
                    r2, d2 = json.loads(rawf.read_text()), _logged_seconds(out, f"long-fill-{rnd}") if rnd > 1 else 0.0
                elif spent + lc["ceiling_usd"] + (b["ceiling_usd"] if args.mode == "both" else 0) > args.max_cost:
                    print(f"  STOP: another full-context call could pass --max-cost (spent ${spent:.4f} so far)")
                    break
                else:
                    ask = (f"Report ONLY on these citing papers, every one of them, in this order: {', '.join(g)}. "
                           f"Your papers array must contain exactly {len(g)} entries with paper_id "
                           f"{', '.join(g)}. Same rules as above.")
                    msgs = long_msgs[:-1] + [{"role": "user", "content": long_msgs[-1]["content"] + "\n\n" + ask}]
                    r2, d2 = call(build_payload(msgs, long_max, args.effort, corpus_schema(), "corpus_report"),
                                  timeout=3600, label=f"long-fill-{tag}")
                    rawf.write_text(json.dumps(r2, indent=1))
                u2 = r2.get("usage", {})
                spent += cost(u2.get("prompt_tokens", 0), u2.get("completion_tokens", 0))
                for k2 in ("prompt_tokens", "completion_tokens"):
                    u[k2] = u.get(k2, 0) + u2.get(k2, 0)
                calls_long += 1
                secs_long += d2
                try:
                    for x in parse_reply(r2).get("papers", []):
                        if x.get("paper_id") in g and x.get("paper_id") not in reports:
                            reports[x["paper_id"]] = x
                except (KeyError, TypeError, json.JSONDecodeError):
                    pass
        if calls_long > 1:
            rep = {"papers": [reports[k] for k in sorted(reports)]}
        results["long"] = {"usage": u, "seconds": round(secs_long, 1), "calls": calls_long,
                           "first_call_papers_reported": len(parse_first(out)),
                           "report": rep,
                           "score": score_corpus(reports, truth, texts)}
        print(f"  done in {dt:.0f}s; prompt_tokens={u.get('prompt_tokens')} completion_tokens={u.get('completion_tokens')}")
    if args.mode in ("baseline", "both"):
        from concurrent.futures import ThreadPoolExecutor
        print(f"Sending {len(base)} baseline calls ({args.workers} at a time) ...", flush=True)

        def one(k):
            raw = out / f"raw_baseline_{k}.json"
            if args.resume and raw.exists():
                return k, json.loads(raw.read_text()), _logged_seconds(out, f"baseline-{k}")
            resp, dt = call(build_payload(base[k]["messages"], args.max_tokens, args.effort), label=f"baseline-{k}")
            (out / f"raw_baseline_{k}.json").write_text(json.dumps(resp, indent=1))
            return k, resp, dt

        reports, usage, secs = {}, [], 0.0
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            for k, resp, dt in ex.map(one, sorted(base)):
                u = resp.get("usage", {})
                usage.append(u)
                secs += dt
                spent += cost(u.get("prompt_tokens", 0), u.get("completion_tokens", 0))
                try:
                    r = parse_reply(resp)
                except (KeyError, TypeError, json.JSONDecodeError):
                    r = {"retracted_works": []}
                reports[k] = (r.get("retracted_works") or [{}])[0] | {"paper_id": k}
        results["baseline"] = {"usage_total": {
            "prompt_tokens": sum(x.get("prompt_tokens", 0) for x in usage),
            "completion_tokens": sum(x.get("completion_tokens", 0) for x in usage)},
            "seconds_sum": round(secs, 1), "calls": len(usage), "report": reports,
            "score": score_corpus(reports, truth, texts)}
    results["actual_cost_usd_at_assumed_list_price"] = round(spent, 5)
    (out / "results.json").write_text(json.dumps(results, indent=1, ensure_ascii=False))
    (out / "scores.json").write_text(json.dumps(
        {m: results[m]["score"]["totals"] for m in ("long", "baseline") if m in results}
        | {"actual_cost_usd_at_assumed_list_price": round(spent, 5)}, indent=1))
    for m in ("long", "baseline"):
        if m in results:
            t = results[m]["score"]["totals"]
            print(f"{m}: found {t['paragraphs_found']}/{t['paragraphs_truth']} citing paragraphs "
                  f"(recall {t['recall']:.0%}); verbatim quotes {t['quotes_verbatim']}/{t['quotes']}")
    print(f"Cost from usage at the assumed list price: ${spent:.5f}. Full results: {out}/results.json")
    return 0


def parse_first(out) -> list[dict]:
    try:
        return parse_reply(json.loads((out / "raw_long.json").read_text())).get("papers", [])
    except Exception:
        return []


def _logged_seconds(out, label: str) -> float:
    log = out / "calls.jsonl"
    rows = [json.loads(x) for x in log.read_text().splitlines() if x.strip()] if log.exists() else []
    return next((r["seconds"] for r in reversed(rows) if r.get("label") == label and r.get("status") == 200), 0.0)


def _norm(s: str) -> str:
    for q in "\u2018\u2019\u2032\u00b4`":
        s = s.replace(q, "'")
    s = s.replace("\u2212", "-").replace("\u00a0", " ").replace("\u2013", "-").replace("\u2014", "-").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    return " ".join(s.lower().split())


def quote_ok(quote: str, text: str) -> bool:
    """Word for word: every piece of the quote (split at ellipses) appears in the paragraph."""
    pieces = [x.strip() for x in re.split(r"\.\.\.|\u2026", _norm(quote)) if x.strip()]
    t = _norm(text)
    return bool(pieces) and all(x in t for x in pieces)


def _pid(raw: str, paper_id: str) -> str:
    m = re.search(r"(D\d+)-?(P\d+)", raw or "")
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    m = re.search(r"P\d+", raw or "")
    return f"{paper_id}-{m.group(0)}" if m else (raw or "")


def paragraph_texts(papers) -> dict[str, str]:
    return {f"D{i:02d}-{x.pid}": x.text for i, (p, _) in enumerate(papers, 1) for x in p.paragraphs}


def score_corpus(reports: dict, truth: dict, texts: dict) -> dict:
    """reports: paper_id -> one report item (schema item). truth: paper_id -> [D01-P003, ...]."""
    per, tot = {}, {"paragraphs_truth": 0, "paragraphs_found": 0, "extra_paragraphs": 0, "quotes": 0,
                    "quotes_verbatim": 0, "papers": len(truth), "papers_reported": 0, "overall": {},
                    "acknowledges_anywhere": 0, "acknowledgement_quotes_verbatim": 0, "papers_full_recall": 0}
    for k, t in truth.items():
        r = reports.get(k) or {}
        cits = r.get("citations", []) or []
        found = {_pid(c.get("paragraph_id", ""), k) for c in cits}
        q_ok = sum(1 for c in cits if quote_ok(c.get("quote", ""), texts.get(_pid(c.get("paragraph_id", ""), k), "")))
        hit = len(set(t) & found)
        ack = bool(r.get("acknowledges_problem_anywhere"))
        ack_ok = ack and quote_ok(r.get("acknowledgement_quote", ""),
                                  texts.get(_pid(r.get("acknowledgement_paragraph_id", ""), k), ""))
        per[k] = {"truth": sorted(t), "found": sorted(found), "missed": sorted(set(t) - found),
                  "recall": hit / len(t) if t else None, "quotes": len(cits), "quotes_verbatim": q_ok,
                  "overall": r.get("overall"), "acknowledges_anywhere": ack, "acknowledgement_quote_verbatim": ack_ok}
        tot["paragraphs_truth"] += len(t)
        tot["paragraphs_found"] += hit
        tot["extra_paragraphs"] += len(found - set(t))
        tot["quotes"] += len(cits)
        tot["quotes_verbatim"] += q_ok
        tot["papers_reported"] += bool(r)
        tot["papers_full_recall"] += bool(t) and hit == len(t)
        o = r.get("overall") or "missing"
        tot["overall"][o] = tot["overall"].get(o, 0) + 1
        tot["acknowledges_anywhere"] += ack
        tot["acknowledgement_quotes_verbatim"] += ack_ok
    tot["recall"] = tot["paragraphs_found"] / tot["paragraphs_truth"] if tot["paragraphs_truth"] else 0.0
    return {"totals": tot, "per_paper": per}
