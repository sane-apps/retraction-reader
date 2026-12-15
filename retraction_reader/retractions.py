"""Find which references are retracted, using only public data:

* Crossref's `updated-by` field, which carries the Retraction Watch database
  (source "retraction-watch") and publisher-registered retraction notices.
* Europe PMC / PubMed publication types ("Retracted Publication") and
  "Retraction in" links.

Then build a dossier for each retracted work: its metadata, the retraction notice text,
and its own full text when Europe PMC has it open access (abstract otherwise).
"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from .net import Fetcher, pmc_fulltext, q
from .paper import Paper, Reference, parse_jats

EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"
CROSSREF = "https://api.crossref.org/v1/works"
RETRACTION_TYPES = {"retraction", "withdrawal", "removal"}


@dataclass
class RetractedWork:
    work_id: str            # RW1, RW2 ... (stable within one run)
    ref: Reference
    title: str
    year: str
    doi: str
    pmid: str
    retraction_date: str    # YYYY-MM-DD when known
    evidence: list[str]     # which public sources flag it
    notice_title: str = ""
    notice_text: str = ""
    notice_source: str = ""
    full_text: str = ""
    full_text_source: str = ""   # "open-access full text" / "abstract only"
    license: str = ""
    extra: dict = field(default_factory=dict)


def epmc_batch_queries(refs: list[Reference], size: int = 40) -> list[str]:
    """Europe PMC answers slowly (~30 s a request), so look references up in batches."""
    pm = [r.pmid for r in refs if r.pmid]
    dois = sorted({r.doi for r in refs if r.doi and not r.pmid})
    out = []
    for i in range(0, len(pm), size):
        out.append("(" + " OR ".join(f"EXT_ID:{x}" for x in pm[i:i + size]) + ") AND SRC:MED")
    for i in range(0, len(dois), size):
        out.append("(" + " OR ".join(f'DOI:"{d}"' for d in dois[i:i + size]) + ")")
    return out


def epmc_search_url(query: str, page_size: int = 1) -> str:
    return f"{EPMC}/search?query={q(query)}&format=json&resultType=core&pageSize={page_size}"


def _epmc_records(f: Fetcher, refs: list[Reference]) -> dict[str, dict]:
    """Map 'pmid:<id>' and 'doi:<doi>' to Europe PMC core records."""
    recs: dict[str, dict] = {}
    for query in epmc_batch_queries(refs):
        d = f.get_json(epmc_search_url(query, 100))
        for r in (d or {}).get("resultList", {}).get("result") or []:
            if r.get("pmid"):
                recs[f"pmid:{r['pmid']}"] = r
            if r.get("doi"):
                recs[f"doi:{r['doi'].lower()}"] = r
    return recs


def _epmc_lookup(f: Fetcher, ref: Reference, recs: dict[str, dict]) -> dict | None:
    if ref.pmid and f"pmid:{ref.pmid}" in recs:
        return recs[f"pmid:{ref.pmid}"]
    if ref.doi and f"doi:{ref.doi}" in recs:
        return recs[f"doi:{ref.doi}"]
    if not ref.pmid and not ref.doi and ref.title and len(ref.title) > 25:
        t = " ".join(re.sub(r"[^\w\s-]", " ", ref.title).split()[:14])
        d = f.get_json(epmc_search_url(f'TITLE:"{t}"'))
        res = (d or {}).get("resultList", {}).get("result") or []
        return res[0] if res else None
    return None


LOOKUP_FAILURES: list[str] = []


def _crossref_work(f: Fetcher, doi: str) -> dict | None:
    try:
        d = f.get_json(f"{CROSSREF}/{q(doi)}")
    except RuntimeError as e:
        if f.offline:
            raise
        LOOKUP_FAILURES.append(f"Crossref {doi}: {e}")
        return None
    return (d or {}).get("message")


def _date(parts) -> str:
    try:
        p = parts["date-parts"][0]
        return "-".join(f"{x:02d}" if i else str(x) for i, x in enumerate(p))
    except Exception:
        return ""


def find_retracted(paper: Paper, f: Fetcher, log=print) -> list[RetractedWork]:
    out: list[RetractedWork] = []
    recs = _epmc_records(f, paper.references)
    epmcs = {r.ref_id: _epmc_lookup(f, r, recs) for r in paper.references}
    for ref in paper.references:
        e = epmcs[ref.ref_id]
        if e:
            ref.doi = ref.doi or (e.get("doi") or "").lower()
            ref.pmid = ref.pmid or e.get("pmid", "")
            ref.pmcid = e.get("pmcid", "") or ""
            ref.open_access = e.get("isOpenAccess") == "Y"
    # Crossref is fast; look DOIs up in parallel.
    with ThreadPoolExecutor(max_workers=3) as pool:
        crs = dict(zip(
            [r.ref_id for r in paper.references],
            pool.map(lambda r: _crossref_work(f, r.doi) if r.doi else None, paper.references),
        ))
    for ref in paper.references:
        ev, rdate, notice_doi, notice_pmid = [], "", "", ""
        epmc = epmcs[ref.ref_id]
        if epmc:
            types = (epmc.get("pubTypeList") or {}).get("pubType") or []
            if "Retracted Publication" in types:
                ev.append("PubMed/Europe PMC: 'Retracted Publication'")
            for cc in (epmc.get("commentCorrectionList") or {}).get("commentCorrection") or []:
                if cc.get("type") == "Retraction in":
                    notice_pmid = cc.get("id", "")
        cr = crs[ref.ref_id]
        if cr:
            for u in cr.get("updated-by") or []:
                if u.get("type") in RETRACTION_TYPES:
                    src = u.get("source", "publisher")
                    label = "Crossref/Retraction Watch" if src == "retraction-watch" else f"Crossref ({src})"
                    if label not in " ".join(ev):
                        ev.append(f"{label}: {u.get('type')}")
                    rdate = rdate or _date(u.get("updated", {}))
                    notice_doi = notice_doi or u.get("DOI", "")
        if not ev:
            continue
        title = (epmc or {}).get("title") or ref.title or ref.text[:160]
        year = str((epmc or {}).get("pubYear") or "")
        rw = RetractedWork(
            work_id=f"RW{len(out)+1}", ref=ref, title=title, year=year,
            doi=ref.doi, pmid=ref.pmid, retraction_date=rdate, evidence=ev,
        )
        _fill_dossier(rw, epmc, notice_doi, notice_pmid, f)
        log(f"  retracted: [{ref.label}] {title[:80]} ({'; '.join(ev)})")
        out.append(rw)
    for msg in LOOKUP_FAILURES:
        log(f"  WARNING: lookup failed, that reference was checked with Europe PMC only: {msg}")
    return out


def _jats_text(xml: str) -> str:
    p = parse_jats(xml)
    lines = [f"Title: {p.title}"]
    sec = None
    for para in p.paragraphs:
        if para.section != sec:
            sec = para.section
            lines.append(f"\n## {sec}")
        lines.append(para.text)
    return "\n".join(lines)


def _fill_dossier(rw: RetractedWork, epmc: dict | None, notice_doi: str, notice_pmid: str, f: Fetcher):
    # Retraction notice: prefer the open full text, then abstract, then title.
    nrec = None
    nquery = ""
    if notice_pmid:
        nquery = "EXT_ID:" + notice_pmid + " AND SRC:MED"
    elif notice_doi:
        nquery = 'DOI:"' + notice_doi + '"'
    if nquery:
        d = f.get_json(epmc_search_url(nquery))
        res = (d or {}).get("resultList", {}).get("result") or []
        nrec = res[0] if res else None
    if nrec:
        rw.notice_title = nrec.get("title", "")
        if not rw.retraction_date:
            rw.retraction_date = nrec.get("firstPublicationDate", "")
        txt = ""
        if nrec.get("pmcid") and nrec.get("isOpenAccess") == "Y":
            xml = pmc_fulltext(f, nrec["pmcid"])
            if xml:
                txt = _jats_text(xml)
                rw.notice_source = f"Europe PMC open-access full text ({nrec['pmcid']})"
        if not txt and nrec.get("abstractText"):
            txt = re.sub(r"<[^>]+>", " ", nrec["abstractText"])
            rw.notice_source = "Europe PMC abstract field"
        rw.notice_text = txt
    if not rw.notice_text and notice_doi:
        cr = _crossref_work(f, notice_doi)
        if cr:
            rw.notice_title = rw.notice_title or " ".join(cr.get("title") or [])
            if cr.get("abstract"):
                rw.notice_text = re.sub(r"<[^>]+>", " ", cr["abstract"])
                rw.notice_source = "Crossref abstract field"
    if not rw.notice_text:
        rw.notice_text = "(Notice text not openly available. Retraction is recorded in: " + "; ".join(rw.evidence) + ".)"
        rw.notice_source = "metadata only"

    # The retracted paper itself.
    if epmc and epmc.get("pmcid") and epmc.get("isOpenAccess") == "Y":
        xml = pmc_fulltext(f, epmc["pmcid"])
        if xml:
            rw.full_text = _jats_text(xml)
            rw.full_text_source = f"open-access full text ({epmc['pmcid']})"
            rw.license = epmc.get("license", "")
    if not rw.full_text:
        abst = re.sub(r"<[^>]+>", " ", (epmc or {}).get("abstractText") or "")
        rw.full_text = f"Title: {rw.title}\n\nAbstract: {' '.join(abst.split())}" if abst else f"Title: {rw.title}"
        rw.full_text_source = "abstract only (full text not open access)"


def cited_fulltexts(paper: Paper, works: list[RetractedWork], f: Fetcher, budget_tokens: int, log=print) -> list[tuple[Reference, str]]:
    """Full text of every other open-access reference, in reference-list order, until the
    token budget is used. NCBI E-utilities fetches them in batches of 20."""
    from .tokens import estimate_tokens
    skip = {w.ref.ref_id for w in works}
    todo = [r for r in paper.references if r.ref_id not in skip and r.pmcid and r.open_access]
    texts: dict[str, str] = {}
    for i in range(0, len(todo), 20):
        batch = todo[i:i + 20]
        ids = ",".join(r.pmcid.replace("PMC", "") for r in batch)
        try:
            xml = f.get_text(f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id={ids}&rettype=xml")
        except RuntimeError as e:
            if f.offline:
                raise
            log(f"  WARNING: could not fetch cited full texts: {e}")
            continue
        if not xml:
            continue
        import xml.etree.ElementTree as ET
        root = ET.fromstring(xml)
        for art in root.iter():
            if not (isinstance(art.tag, str) and art.tag.endswith("article")) or art.tag.endswith("articleset"):
                continue
            ids_here = {"PMC" + (x.text or "").replace("PMC", "") for x in art.iter() if isinstance(x.tag, str)
                        and x.tag.endswith("article-id") and x.get("pub-id-type") in ("pmc", "pmcid")}
            body = ET.tostring(art, encoding="unicode")
            for r in batch:
                if r.pmcid in ids_here and "<body" in body:
                    texts[r.ref_id] = _jats_text(body)
    out, used = [], 0
    for r in todo:
        t = texts.get(r.ref_id)
        if not t:
            continue
        n = estimate_tokens(t)
        if used + n > budget_tokens:
            log(f"  context budget reached; stopped before reference [{r.label}]")
            break
        out.append((r, t))
        used += n
    log(f"  loaded full text of {len(out)} other open-access references (~{used:,} tokens)")
    return out
