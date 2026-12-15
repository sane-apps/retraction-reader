"""Reverse mode: one retracted paper, every open-access paper that cites it, one call.

This is where the 4M-token window matters: dozens of full papers, each with citations
scattered through it, plus the retracted paper and its retraction notice, read together.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from .net import Fetcher
from .paper import Paper, Reference, parse_jats
from .prompts import render_dossier
from .retractions import EPMC, RetractedWork, epmc_search_url, find_retracted
from .tokens import estimate_tokens

CORPUS_INSTRUCTIONS = """You are checking how a set of scientific papers (the CITING PAPERS) use one retracted work.

You will get:
1. A dossier for the RETRACTED WORK: when and why it was retracted (the retraction notice) and its own text.
2. Many CITING PAPERS in full. Each starts with <citing_paper id="D07" ...> and its paragraphs are numbered like [D07-P012 | Discussion]. Each paper's reference list is included; the attribute reference_label tells you which number the retracted work has in that paper.

For EVERY citing paper:
A. Find EVERY place it cites the retracted work: numbered markers such as "[19]" or "(19)", ranges such as "17-21" that include it, author-year forms, and narrative mentions of the first author. Check tables and figure captions. Do not stop at the first one.
B. Classify each citation as exactly one of:
   - "substantive": the paper leans on the retracted work's finding, data, method, reagent, primer or conclusion to justify the study, design its methods or interpret its results.
   - "passing": background or one of several examples; the claim stands without it.
   - "aware": the sentence itself shows the authors know the work is retracted, discredited, contaminated, or failed to replicate.
C. Read the WHOLE paper and say whether it shows awareness of the retraction or of the problem behind it ANYWHERE, even in a paragraph that does not repeat the reference number. Quote it if so.
D. Say which retracted claim the paper relies on and whether the retraction undermines that claim.

Rules: quote word for word and give the paragraph id; judge only from the texts given, not outside knowledge; papers published before the retraction date get timing "published_before_retraction". Return one entry per citing paper, in the order given. Return JSON only."""


def corpus_schema() -> dict:
    from .prompts import SCHEMA
    item = dict(SCHEMA["properties"]["retracted_works"]["items"])
    props = dict(item["properties"])
    props.pop("work_id")
    props["paper_id"] = {"type": "string"}
    item["properties"] = props
    item["required"] = ["paper_id"] + [r for r in item["required"] if r != "work_id"]
    return {"type": "object", "additionalProperties": False, "required": ["papers"],
            "properties": {"papers": {"type": "array", "items": item}}}


def _norm_title(t: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", (t or "").lower()).split())[:60]


def target_work(pmid: str, f: Fetcher) -> RetractedWork:
    d = f.get_json(epmc_search_url(f"EXT_ID:{pmid} AND SRC:MED"))
    rec = ((d or {}).get("resultList", {}).get("result") or [None])[0]
    if not rec:
        raise SystemExit(f"PMID {pmid} not found in Europe PMC")
    ref = Reference("target", "target", rec.get("title", ""), rec.get("title", ""),
                    (rec.get("doi") or "").lower(), pmid)
    one = Paper("target", "", "", "", [], [ref], False)
    works = find_retracted(one, f, log=lambda *_: None)
    if not works:
        raise SystemExit(f"PMID {pmid} is not flagged as retracted by Crossref or PubMed.")
    return works[0]


def citing_papers(work: RetractedWork, f: Fetcher, max_papers: int, budget_tokens: int,
                  after_retraction_only: bool, log=print) -> list[tuple[Paper, str]]:
    """Return [(paper, ref_id_of_target_in_that_paper)], newest first, within the budget."""
    cites, page = [], 1
    while True:
        d = f.get_json(f"{EPMC}/MED/{work.pmid}/citations?format=json&pageSize=1000&page={page}")
        batch = ((d or {}).get("citationList") or {}).get("citation") or []
        cites += batch
        if len(batch) < 1000:
            break
        page += 1
    ryear = int((work.retraction_date or "0")[:4] or 0)
    cites = [c for c in cites if c.get("source") == "MED"]
    if after_retraction_only and ryear:
        cites = [c for c in cites if int(c.get("pubYear") or 0) > ryear]
    cites.sort(key=lambda c: (-int(c.get("pubYear") or 0), c["id"]))
    log(f"  {len(cites)} citing papers in PubMed{' after the retraction' if after_retraction_only else ''}")

    # Which of them have open-access full text? (batched: Europe PMC is slow per request)
    pmc_of: dict[str, str] = {}
    ids = [c["id"] for c in cites]
    for i in range(0, len(ids), 40):
        query = "(" + " OR ".join(f"EXT_ID:{x}" for x in ids[i:i + 40]) + ") AND SRC:MED AND OPEN_ACCESS:y"
        d = f.get_json(epmc_search_url(query, 100))
        for r in (d or {}).get("resultList", {}).get("result") or []:
            if r.get("pmcid"):
                pmc_of[r["pmid"]] = r["pmcid"]
    todo = [pmc_of[c["id"]] for c in cites if c["id"] in pmc_of][:max_papers]
    log(f"  {len(pmc_of)} of them are open access; fetching up to {len(todo)}")

    out, used = [], 0
    tnorm = _norm_title(work.title)
    for i in range(0, len(todo), 20):
        chunk = todo[i:i + 20]
        xml = f.get_text("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id="
                         + ",".join(x.replace("PMC", "") for x in chunk) + "&rettype=xml")
        if not xml:
            continue
        root = ET.fromstring(xml)
        for art in [a for a in root if isinstance(a.tag, str) and a.tag.split("}")[-1] == "article"]:
            try:
                p = parse_jats(ET.tostring(art, encoding="unicode"))
            except ET.ParseError:
                continue
            ids_here = [x.text for x in art.iter() if isinstance(x.tag, str) and x.tag.endswith("article-id")
                        and x.get("pub-id-type") in ("pmc", "pmcid")]
            p.source = "PMC" + (ids_here[0] or "").replace("PMC", "") if ids_here else "PMC?"
            rid = next((r.ref_id for r in p.references
                        if (work.pmid and r.pmid == work.pmid) or (work.doi and r.doi == work.doi)
                        or (tnorm and _norm_title(r.title) == tnorm)), None)
            if rid is None or not p.paragraphs:
                continue  # body not available, or citation not found in the reference list
            n = estimate_tokens(" ".join(x.text for x in p.paragraphs)) + estimate_tokens(" ".join(r.text for r in p.references))
            if used + n > budget_tokens:
                log("  context budget reached")
                return out
            out.append((p, rid))
            used += n
    log(f"  loaded {len(out)} citing papers (~{used:,} tokens)")
    return out


def render_corpus(work: RetractedWork, papers: list[tuple[Paper, str]]) -> list[dict]:
    parts = ["<retracted_work>", render_dossier(work), "</retracted_work>"]
    for i, (p, rid) in enumerate(papers, 1):
        did = f"D{i:02d}"
        label = p.ref_by_id()[rid].label
        parts.append(f'<citing_paper id="{did}" source="{p.source}" year="{p.year}" reference_label="{label}">')
        parts.append(f"Title: {p.title}\nDOI: {p.doi}")
        parts += [f"[{did}-{x.pid} | {x.section}] {x.text}" for x in p.paragraphs]
        parts.append("References:\n" + "\n".join(f"[{r.label}] {r.text}" for r in p.references))
        parts.append("</citing_paper>")
    parts.append(f"Retracted work retracted on {work.retraction_date or 'unknown date'}. "
                 f"Report on all {len(papers)} citing papers, D01 to D{len(papers):02d}.")
    return [{"role": "system", "content": CORPUS_INSTRUCTIONS}, {"role": "user", "content": "\n\n".join(parts)}]


def ground_truth(papers: list[tuple[Paper, str]]) -> dict[str, list[str]]:
    return {f"D{i:02d}": [f"D{i:02d}-{pid}" for pid in p.cited_in(rid)] for i, (p, rid) in enumerate(papers, 1)}
