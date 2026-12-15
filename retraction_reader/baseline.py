"""Short-context baseline: the usual retrieval (RAG) setup, with the same model.

Everything (the citing paper, its reference list and each retracted work's dossier) is cut
into ~chunk_tokens pieces. For each retracted work we rank chunks with BM25 using a query
made of the retracted paper's title, first-author surname and reference number, and send
the top k_paper chunks of the citing paper plus the top k_work chunks of the retracted
work's notice and text to the model, one call per retracted work.

Because PubMed Central XML tags every in-text citation, we can measure, without calling any
model, how many of the paragraphs that actually cite the retracted work the retriever hands
over. Whatever it misses, the model never sees.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from .paper import Paper
from .prompts import INSTRUCTIONS, render_dossier, render_references, timing_note
from .retractions import RetractedWork
from .tokens import estimate_tokens

WORD = re.compile(r"[a-z0-9]+")
STOP = set("the a an of in and or to for with on by is are was were be as at from that this these those it its".split())


def tokenize(s: str) -> list[str]:
    return [w for w in WORD.findall(s.lower()) if w not in STOP]


@dataclass
class Chunk:
    cid: str
    origin: str          # "paper" or a work_id
    text: str
    paragraph_ids: list[str]


def make_chunks(paper: Paper, works: list[RetractedWork], chunk_tokens: int = 400) -> list[Chunk]:
    chunks: list[Chunk] = []
    buf, ids, size = [], [], 0
    for p in paper.paragraphs:
        line = f"[{p.pid} | {p.section}] {p.text}"
        t = estimate_tokens(line)
        if buf and size + t > chunk_tokens:
            chunks.append(Chunk(f"C{len(chunks)+1}", "paper", "\n\n".join(buf), ids))
            buf, ids, size = [], [], 0
        buf.append(line)
        ids.append(p.pid)
        size += t
    if buf:
        chunks.append(Chunk(f"C{len(chunks)+1}", "paper", "\n\n".join(buf), ids))
    refs = render_references(paper).split("\n")
    for i in range(0, len(refs), 12):
        chunks.append(Chunk(f"C{len(chunks)+1}", "references", "\n".join(refs[i:i + 12]), []))
    for w in works:
        words = (w.notice_text + "\n\n" + w.full_text).split()
        step = int(chunk_tokens * 0.75)  # ~0.75 words per token
        for i in range(0, len(words), step):
            chunks.append(Chunk(f"C{len(chunks)+1}", w.work_id, " ".join(words[i:i + step]), []))
    return chunks


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.docs, self.k1, self.b = docs, k1, b
        self.avg = sum(map(len, docs)) / max(1, len(docs))
        df = Counter(t for d in docs for t in set(d))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
        self.tf = [Counter(d) for d in docs]

    def scores(self, query: list[str]) -> list[float]:
        out = []
        for d, tf in zip(self.docs, self.tf):
            s = 0.0
            for t in query:
                if t in tf:
                    f = tf[t]
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * len(d) / self.avg))
            out.append(s)
        return out


def query_for(w: RetractedWork) -> str:
    surname = re.split(r"[\s,]", w.ref.text.strip(), maxsplit=1)[0]
    return f"{w.title} {surname} {w.ref.label} retracted retraction"


def retrieve(chunks: list[Chunk], w: RetractedWork, k_paper: int, k_work: int) -> list[Chunk]:
    """Fair split: the best k_paper chunks of the citing paper (incl. its reference list) and
    the best k_work chunks of this retracted work's notice + text."""
    query = tokenize(query_for(w))
    picked = []
    for pool, k in (([c for c in chunks if c.origin in ("paper", "references")], k_paper),
                    ([c for c in chunks if c.origin == w.work_id], k_work)):
        if not pool:
            continue
        sc = BM25([tokenize(c.text) for c in pool]).scores(query)
        picked += [pool[i] for i in sorted(range(len(pool)), key=lambda i: -sc[i])[:k]]
    return picked


def build_baseline(paper: Paper, works: list[RetractedWork], k_paper: int = 6, k_work: int = 4, chunk_tokens: int = 400):
    """Return [(work, messages, retrieved_chunks)], one model call per retracted work."""
    chunks = make_chunks(paper, works, chunk_tokens)
    calls = []
    for w in works:
        got = retrieve(chunks, w, k_paper, k_work)
        excerpt = "\n\n---\n\n".join(f"(excerpt {c.cid}, from {c.origin})\n{c.text}" for c in got)
        # The dossier header (reference, dates, notice title) is always included; only the
        # bodies of the paper and of the retracted work are subject to retrieval.
        header = render_dossier(w, body="(only the retrieved excerpts below are available)")
        user = "\n\n".join([
            "NOTE: You only see excerpts retrieved from the citing paper and the retracted work, not the whole documents.",
            "<dates>", timing_note(paper, [w]), "</dates>",
            "<retracted_works>", header, "</retracted_works>",
            "<retrieved_excerpts>", excerpt, "</retrieved_excerpts>",
            f"Check this retracted work: {w.work_id} = reference [{w.ref.label}].",
        ])
        calls.append((w, [{"role": "system", "content": INSTRUCTIONS}, {"role": "user", "content": user}], got))
    return calls
