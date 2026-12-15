"""Prompt and output schema. Written for this project; plain wording on purpose."""
from __future__ import annotations

from .paper import Paper
from .retractions import RetractedWork

INSTRUCTIONS = """You are checking how one scientific paper (the CITING PAPER) uses works it cites that have since been retracted.

You will get:
1. The full CITING PAPER, split into numbered paragraphs like [P012 | Discussion], followed by its reference list.
2. A dossier for each RETRACTED WORK: which reference number it is, when and why it was retracted (the retraction notice), and the retracted paper's own text.

Your job, for every retracted work:
A. Find EVERY place in the citing paper that cites it. Citations can look like "[19]", "(19)", "19,22", a range such as "[17-21]" that includes it, an author-year form such as "(Smith et al., 2006)", or a narrative mention such as "Smith and colleagues found". Check tables and figure captions too. Do not stop at the first one.
B. Classify each citation as exactly one of:
   - "substantive": the citing paper leans on the retracted work. Its finding, data, method, reagent, primer, cell line or conclusion is used to justify the study, design its methods, or interpret its results. Removing it would weaken the citing paper's argument.
   - "passing": background or a list of examples; the claim would stand without it (for example one of several references for a general statement).
   - "aware": the sentence itself shows the authors know the work is retracted, discredited, contaminated, or failed to replicate.
C. Read the WHOLE citing paper, not only the citing sentences, and say whether the authors show awareness of the retraction or of the problem behind it ANYWHERE (for example a later paragraph about contamination that never repeats the reference number). Quote it if so.
D. Using the retraction notice and the retracted paper's text, say which specific retracted claim the citing paper relies on, and whether that claim is the one the retraction undermines.

Rules:
- Quote the citing sentence word for word from the citing paper, and give its paragraph id.
- Do not use outside knowledge about whether a claim is true. Judge only from the texts given.
- The citing paper's publication year and the retraction date are given; a paper written before the retraction cannot be blamed for not knowing, so note "published before retraction" in that case.
- If you find no citation of a retracted work in the text, return it with an empty citations list and overall "not_cited_in_text".
Return JSON only, matching the schema."""

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["retracted_works"],
    "properties": {
        "retracted_works": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "work_id", "reference_label", "overall", "timing",
                    "acknowledges_problem_anywhere", "acknowledgement_quote",
                    "acknowledgement_paragraph_id", "relied_on_claim",
                    "claim_undermined_by_retraction", "citations",
                ],
                "properties": {
                    "work_id": {"type": "string"},
                    "reference_label": {"type": "string"},
                    "overall": {"type": "string", "enum": ["substantive", "passing", "aware", "not_cited_in_text"]},
                    "timing": {"type": "string", "enum": ["published_before_retraction", "published_after_retraction", "unknown"]},
                    "acknowledges_problem_anywhere": {"type": "boolean"},
                    "acknowledgement_quote": {"type": "string"},
                    "acknowledgement_paragraph_id": {"type": "string"},
                    "relied_on_claim": {"type": "string"},
                    "claim_undermined_by_retraction": {"type": "string", "enum": ["yes", "no", "partly", "unclear"]},
                    "citations": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["paragraph_id", "section", "quote", "classification", "reason"],
                            "properties": {
                                "paragraph_id": {"type": "string"},
                                "section": {"type": "string"},
                                "quote": {"type": "string"},
                                "classification": {"type": "string", "enum": ["substantive", "passing", "aware"]},
                                "reason": {"type": "string"},
                            },
                        },
                    },
                },
            },
        }
    },
}


def render_paper(paper: Paper, paragraphs=None) -> str:
    paras = paper.paragraphs if paragraphs is None else paragraphs
    lines = [f"Title: {paper.title}", f"Year: {paper.year or 'unknown'}", f"DOI: {paper.doi or 'unknown'}", ""]
    for p in paras:
        lines.append(f"[{p.pid} | {p.section}] {p.text}")
    return "\n\n".join(lines)


def render_references(paper: Paper) -> str:
    return "\n".join(f"[{r.label}] {r.text}" for r in paper.references)


def render_dossier(rw: RetractedWork, body: str | None = None) -> str:
    return "\n".join([
        f'<retracted_work id="{rw.work_id}" reference_label="{rw.ref.label}">',
        f"Reference as listed in the citing paper: {rw.ref.text}",
        f"Title: {rw.title}",
        f"Published: {rw.year or 'unknown'}   DOI: {rw.doi or 'unknown'}",
        f"Retracted: {rw.retraction_date or 'date unknown'}   Flagged by: {'; '.join(rw.evidence)}",
        f"<retraction_notice title=\"{rw.notice_title}\" source=\"{rw.notice_source}\">",
        rw.notice_text.strip(),
        "</retraction_notice>",
        f'<retracted_paper_text source="{rw.full_text_source}">',
        (body if body is not None else rw.full_text).strip(),
        "</retracted_paper_text>",
        "</retracted_work>",
    ])


def timing_note(paper: Paper, works: list[RetractedWork]) -> str:
    rows = [f"Citing paper publication year: {paper.year or 'unknown'}"]
    for w in works:
        rows.append(f"{w.work_id} (reference [{w.ref.label}]) retracted: {w.retraction_date or 'unknown'}")
    return "\n".join(rows)


def render_cited(cited) -> list[str]:
    if not cited:
        return []
    parts = ["<other_cited_works note=\"Full text of the citing paper's other open-access references. Use them to judge whether the citing paper's own sources already undermine a retracted claim.\">"]
    for r, t in cited:
        parts.append(f'<cited_work reference_label="{r.label}">\n{t.strip()}\n</cited_work>')
    parts.append("</other_cited_works>")
    return parts


def build_long_context(paper: Paper, works: list[RetractedWork], cited=None) -> list[dict]:
    user = "\n\n".join([
        "<citing_paper>", render_paper(paper), "</citing_paper>",
        "<citing_paper_references>", render_references(paper), "</citing_paper_references>",
        "<dates>", timing_note(paper, works), "</dates>",
        "<retracted_works>", *(render_dossier(w) for w in works), "</retracted_works>",
        *render_cited(cited),
        f"Check these retracted works: {', '.join(f'{w.work_id} = reference [{w.ref.label}]' for w in works)}.",
    ])
    return [{"role": "system", "content": INSTRUCTIONS}, {"role": "user", "content": user}]
