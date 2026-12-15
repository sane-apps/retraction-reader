"""Turn a paper (JATS XML from PubMed Central, a PDF, or plain text) into numbered paragraphs
plus a parsed reference list.

For JATS we also record *where each reference is cited* (from <xref> tags). That ground
truth is never shown to the model; it is only used to score how much of it each mode sees.
"""
from __future__ import annotations

import re
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s\"<>]+?)(?=[\s\"<>]|[.,;)\]]*(?:\s|$))", re.I)


@dataclass
class Paragraph:
    pid: str
    section: str
    text: str
    cites: set[str] = field(default_factory=set)  # ref ids cited here (JATS only)


@dataclass
class Reference:
    ref_id: str
    label: str
    text: str
    title: str = ""
    doi: str = ""
    pmid: str = ""
    pmcid: str = ""          # filled in by the retraction lookup
    open_access: bool = False


@dataclass
class Paper:
    source: str
    title: str
    year: str
    doi: str
    paragraphs: list[Paragraph]
    references: list[Reference]
    has_ground_truth: bool

    def ref_by_id(self) -> dict[str, Reference]:
        return {r.ref_id: r for r in self.references}

    def cited_in(self, ref_id: str) -> list[str]:
        return [p.pid for p in self.paragraphs if ref_id in p.cites]


def _clean(s: str) -> str:
    return " ".join(s.split())


def _text(el) -> str:
    return _clean("".join(el.itertext())) if el is not None else ""


def _strip_ns(root):
    for el in root.iter():
        if isinstance(el.tag, str) and "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    return root


def _range_labels(xref_text: str) -> list[str]:
    """'28-31' or '28–31' -> ['28','29','30','31']; JATS often links only the two ends."""
    out = []
    for a, b in re.findall(r"(\d+)\s*[–—-]\s*(\d+)", xref_text):
        a, b = int(a), int(b)
        if 0 < b - a < 50:
            out += [str(i) for i in range(a, b + 1)]
    return out


def parse_jats(xml_text: str, source: str = "jats") -> Paper:
    root = _strip_ns(ET.fromstring(xml_text))
    if root.tag != "article":  # NCBI efetch wraps it in <pmc-articleset>
        found = root.find(".//article")
        root = found if found is not None else root
    front = root.find("front")
    meta = front.find("article-meta") if front is not None else None
    title = _text(meta.find(".//article-title")) if meta is not None else ""
    year = _text(meta.find(".//pub-date/year")) if meta is not None else ""
    doi = ""
    if meta is not None:
        for aid in meta.findall("article-id"):
            if aid.get("pub-id-type") == "doi":
                doi = _text(aid)

    refs: list[Reference] = []
    for r in root.iter("ref"):
        rid = r.get("id") or f"ref{len(refs)+1}"
        label = _text(r.find("label")).strip(".[]() ") or str(len(refs) + 1)
        cit = r.find("element-citation")
        if cit is None:
            cit = r.find("mixed-citation")
        # Rendered text excludes PMC-added <related-article> (it would leak the answer).
        if cit is not None:
            parts = []
            for child in cit:
                if child.tag == "related-article":
                    continue
                if child.tag == "person-group":
                    names = [
                        _clean(f"{_text(n.find('surname'))} {_text(n.find('given-names'))}")
                        for n in child.findall("name")
                    ]
                    if child.find("etal") is not None:
                        names.append("et al.")
                    parts.append(", ".join(names))
                else:
                    t = _text(child)
                    if t:
                        parts.append(t)
            text = ". ".join(x.rstrip(". ") for x in parts) + "."
        else:
            text = _text(r)
        rtitle = _text(r.find(".//article-title"))
        rdoi = rpmid = ""
        for pid in r.iter("pub-id"):
            t = pid.get("pub-id-type")
            if t == "doi":
                rdoi = _text(pid)
            elif t == "pmid":
                rpmid = _text(pid)
        if not rdoi:
            m = DOI_RE.search(text)
            rdoi = m.group(1) if m else ""
        refs.append(Reference(rid, label, text, rtitle, rdoi.lower(), rpmid))
    label_to_id = {r.label.strip(".[]() "): r.ref_id for r in refs}

    paras: list[Paragraph] = []

    def add(section: str, el):
        cites = set()
        xrefs = [x for x in el.iter("xref") if x.get("ref-type") == "bibr"]
        id_to_label = {r.ref_id: r.label.strip(".[]() ") for r in refs}
        for i, x in enumerate(xrefs):
            cites.update((x.get("rid") or "").split())
            labels = _range_labels(_text(x))
            # "<xref>1</xref>&#8211;<xref>3</xref>": a range whose middle has no tag.
            if i + 1 < len(xrefs) and (x.tail or "").strip() in ("-", "\u2013", "\u2014"):
                a = id_to_label.get((x.get("rid") or "").split()[-1] if x.get("rid") else "", "")
                b = id_to_label.get((xrefs[i + 1].get("rid") or "").split()[0] if xrefs[i + 1].get("rid") else "", "")
                labels += _range_labels(f"{a}-{b}")
            for lab in labels:
                if lab in label_to_id:
                    cites.add(label_to_id[lab])
        txt = _text(el)
        if txt:
            paras.append(Paragraph(f"P{len(paras)+1:03d}", section, txt, cites))

    if meta is not None:
        for ab in meta.findall("abstract"):
            for p in ab.iter("p"):
                add("Abstract", p)
    body = root.find("body")
    if body is not None:
        def walk(node, path):
            for child in node:
                if child.tag == "sec":
                    t = _text(child.find("title"))
                    walk(child, (path + " > " + t) if path and t else (t or path))
                elif child.tag == "p":
                    add(path or "Body", child)
                elif child.tag in ("table-wrap", "fig"):
                    cap = child.find("caption")
                    if cap is not None:
                        add((path or "Body") + " (caption)", cap)
                elif child.tag in ("list", "disp-quote", "boxed-text"):
                    for p in child.iter("p"):
                        add(path or "Body", p)
        walk(body, "")
    back = root.find("back")
    if back is not None:
        for sec in back.iter("sec"):
            t = _text(sec.find("title")) or "Back matter"
            for p in sec.findall("p"):
                add(t, p)
        for fn in back.iter("fn"):
            add("Footnotes", fn)
    return Paper(source, title, year, doi, paras, refs, has_ground_truth=True)


def parse_text(text: str, source: str = "text") -> Paper:
    """Plain text: paragraphs split on blank lines; references found after a 'References' heading."""
    text = text.replace("\r", "")
    m = re.search(r"\n\s*(References|REFERENCES|Bibliography|Literature Cited)\s*\n", text)
    body, refs_txt = (text[: m.start()], text[m.end():]) if m else (text, "")
    blocks = [b for b in re.split(r"\n\s*\n", body) if _clean(b)]
    paras, section = [], "Body"
    for b in blocks:
        c = _clean(b)
        if len(c) < 60 and not c.endswith("."):  # heading-like line
            section = c
            continue
        paras.append(Paragraph(f"P{len(paras)+1:03d}", section, c))
    refs: list[Reference] = []
    entries = re.split(r"\n(?=\s*\[?\d{1,3}[\].)]?\s+[A-Z])", "\n" + refs_txt) if refs_txt else []
    for e in entries:
        c = _clean(e)
        if len(c) < 20:
            continue
        lm = re.match(r"\[?(\d{1,3})[\].)]?\s+", c)
        label = lm.group(1) if lm else str(len(refs) + 1)
        dm = DOI_RE.search(c)
        refs.append(Reference(f"ref{label}", label, c, "", dm.group(1).lower() if dm else ""))
    title = paras[0].text[:200] if paras else ""
    return Paper(source, title, "", "", paras, refs, has_ground_truth=False)


def load_paper(path_or_id: str, fetcher=None) -> Paper:
    """Accepts a PMCID (PMC1234567), a .xml (JATS) file, a .pdf, or a .txt file."""
    if re.fullmatch(r"PMC\d+", path_or_id):
        if fetcher is None:
            raise ValueError("A PMCID needs network or a cache")
        from .net import pmc_fulltext
        xml = pmc_fulltext(fetcher, path_or_id)
        if not xml:
            raise SystemExit(f"No open-access full text for {path_or_id} in Europe PMC")
        return parse_jats(xml, source=path_or_id)
    p = Path(path_or_id)
    if p.suffix.lower() == ".xml":
        return parse_jats(p.read_text(), source=p.name)
    if p.suffix.lower() == ".pdf":
        out = subprocess.run(["pdftotext", "-enc", "UTF-8", str(p), "-"], capture_output=True, text=True, check=True)
        return parse_text(out.stdout, source=p.name)
    return parse_text(p.read_text(), source=p.name)
