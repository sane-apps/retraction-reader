# Retraction Reader

**Retraction Reader feeds whole scientific papers, their retracted references, and the retraction notices to SubQ Savant in one long-context request to expose which papers still rely on retracted research.**

![Retraction Reader demo](media/demo.gif)

Citation databases already tell you *that* a paper cites a retracted work. They cannot tell you *how* the paper uses it. Retraction Reader reads entire open-access papers in one pass, finds every place a retracted work is cited, quotes the exact sentence, and classifies each citation as `substantive` (relies on the retracted claim or method), `passing` (background mention), or `aware` (acknowledges the retraction or flaw).

## Verified numbers

We tested SubQ Savant 1.4 (`subq-savant-1.4`, `reasoning_effort: low`) in two settings: a reproducible whole-paper head-to-head benchmark inside this repository, and SaneCite's production open-access corpus run.

### Whole-paper benchmark (this repo, live run 15 Dec 2026)

| Metric | Savant long context | BM25 retrieval baseline |
|---|---|---|
| Scope | 1 retracted XMRV paper + notice + 60 full citing papers | Same 60 papers, top 6 citing + top 4 retracted chunks |
| Input tokens per call (actual) | **852,113** (all 60 papers in one context) | 6,360 average (60 separate calls) |
| **Citing paragraphs found (of 112 PMC-tagged)** | **94 (84%)** | **57 (51%)** (retriever only showed 67) |
| Papers with 100% citation recall | **50 of 60** | 33 of 60 |
| False "not cited in text" papers | **4 of 60** | 23 of 60 |
| Quote-verified problem acknowledgements | **37 papers** | 11 papers |
| Model time (sum of calls) | **1,330 s** | 1,663 s |
| Paid cost | **$0** (preview; $0.642 at $0.10/$0.50 list rates) | $0 ($0.088 at list rates) |

### Production scale (SaneCite open-access corpus on SubQ Savant 1.4)

| Metric | Verified result |
|---|---|
| Reachable retracted-citation pairs harvested | **159,414** |
| Extracted citation contexts read by Savant 1.4 | **86,625 of 86,625** (across 54,127 pairs) |
| API and schema errors | **0** (all 86,625 rows `response_status=completed`, 0 duplicates) |
| Total tokens processed | **152.4M** (103.0M input + 49.4M output including reasoning) |
| Label breakdown | **34,227 substantive (39.5%)**, 47,624 perfunctory (55.0%), 2,271 aware (2.6%), 2,503 unclear (2.9%) |
| Human-audited gold set (`confirm_v33`, 150 pairs) | **142/150 (94.7%)** run 1, **141/150 (94.0%)** run 2 (6/6 on `aware`, 53/57 on `substantive`) |
| Agreement with first reader (51,949 resolved encoder rows) | **86.5%** (44,925 agreed; 36,688 passed strict verbatim quote checks) |
| Paid cost | **$0** (86,126 read during free preview window; 499 finished on existing preview credit, no card on file) |

## Verified findings

Every example below is checked directly against primary publisher XML, Crossref retraction records, and our saved model outputs.

1. **Oncology review citing a retracted virus paper as established evidence 7 years later.**
   A 2019 review in *World Journal of Oncology* ([PMC6497009](https://pmc.ncbi.nlm.nih.gov/articles/PMC6497009/), DOI `10.14740/wjon1191`) cites Urisman et al. 2006 (PMID `16609730`, DOI `10.1371/journal.ppat.0020025`), which was retracted on 2012-09-18 after editors concluded the reported XMRV virus was laboratory contamination. Under *Etiology and Risk Factors* (`P035`), the 2019 review writes: `"Of note, analysis of human prostate cancer samples from patients with RNASEL mutations showed the presence of retrovirus unveiling the importance of antiviral defenses to prostate cancer development [59]."` Savant long context caught it with 100% recall and classified it as `substantive`. The retrieval baseline reported `not_cited_in_text`.

2. **Prostate-cancer study relying on a retracted PCR protocol in Methods while noting contamination in Discussion.**
   A 2015 study ([PMC4700873](https://pmc.ncbi.nlm.nih.gov/articles/PMC4700873/), DOI `10.5812/ircmj.19439`) cites the same retracted 2006 XMRV paper three times (`P009`, `P015`, `P031`). In Methods (`P015`), it runs its real-time PCR assay following the retracted paper's protocol. In a separate Discussion paragraph that never repeats reference number `(19)`, the authors note that XMRV findings `"may be a consequence of PCR contamination"`. Only a whole-paper reader connects the Methods reliance to the unlinked Discussion caveat. Savant found all 3 citations (100% recall). The retrieval baseline missed 2 of 3 (33% recall) and labeled the paper `not_cited_in_text`.

3. **2025 climate-economics study citing a 2023-retracted paper as direct empirical support.**
   In the 86,625-context SaneCite Savant run, a March 2025 study (DOI `10.15388/tibe.2025.24.2.6`) cites Kirikkaleli et al. 2022 (DOI `10.1007/s11356-022-23026-4`, retracted 2023-03-29, two years earlier) as direct backing for its results: `"These results are supported by Kirikkaleli et al. (2022), who show that the consumption of clean energy, such as solar power, wind power, biomass and biofuel, does not create any harmful..."` In the same corpus, an October 2024 plant-biology paper (DOI `10.1186/s42483-024-00273-6`) still runs its infiltration assay `"using a previously described method (Brigneti et al. 5)"`, citing DOI `10.1093/emboj/17.22.6739` nine years after its 2015 retraction.

## Why this needs Savant's long context

Answering how a paper uses a retracted reference requires three things in the same context window:

1. **Every citation, wherever it sits.** Citations of one work appear across the Introduction, Methods, figure captions, and Discussion as `[19]`, ranges like `17-21`, or `"Urisman et al."`. The number only resolves against the reference list at the end of the paper.
2. **Awareness can sit anywhere.** A paper may note the retraction or contamination in a Discussion paragraph that never repeats the citation number.
3. **What was retracted.** You need both the retraction notice and the retracted paper's own text to judge whether the citing paper leans on the claim that failed.

Chunked retrieval (RAG) breaks these links before the model sees a single token. We measured that directly without calling any model. PubMed Central XML tags every in-text citation, giving exact ground truth for which paragraphs cite the retracted work. Across the 60 open-access papers citing the retracted 2006 XMRV study, a standard BM25 retriever (top 6 chunks of each citing paper plus top 4 chunks of the retracted paper) **missed 45 of the 112 citing paragraphs (60% retriever ceiling)**, leaving gaps in 18 of the 60 papers. A model cannot classify a citation the retriever drops. Savant reads all 60 papers in full, **852,113 tokens in one request**.

## Quick start

Python 3.10+ with zero external dependencies. Install `pdftotext` (poppler) only if you pass local PDF files.

```bash
git clone https://github.com/sane-apps/retraction-reader.git && cd retraction-reader

# Dry run (default, no API key needed): checks retractions, builds prompts, counts tokens, estimates cost.
python3 -m retraction_reader PMC4700873
python3 -m retraction_reader --audit-retracted 16609730

# Live run on SubQ Savant (refuses to run if worst-case cost exceeds --max-cost).
export SUBQ_API_KEY=...
python3 -m retraction_reader --audit-retracted 16609730 --mode both --live --fill-missing 10 --max-cost 2.00
```

You can also pass `--with-cited-fulltext` to include every other open-access reference the paper cites, or pass your own JATS XML, PDF, or plain-text file:

```bash
python3 -m retraction_reader PMC4700873 --with-cited-fulltext
python3 -m retraction_reader paper.pdf
```

Outputs write to `--out` (default `out/`): `plan.json` (retracted works, ground-truth citation locations, token counts, cost estimate), `prompt_long.json` and `prompt_baseline.json` (the exact requests), and after a live run `results.json` and the raw API responses.

## How it uses Savant

| Mode | What goes into one Savant call | Measured size |
|---|---|---|
| Single paper | Full citing paper (numbered paragraphs + reference list) + each retracted reference's retraction notice and full text | ~22K tokens |
| Single paper + `--with-cited-fulltext` | The above plus the full text of every other open-access paper it cites (exposes when a paper's own sources undercut the retracted claim) | 80,871 tokens (actual on PMC4700873) |
| Reverse audit `--audit-retracted PMID` | One retracted paper + notice + up to N full open-access citing papers | 852,113 tokens for 60 papers (actual); capped by `--context-budget` (default 3.5M of Savant's 4M window) |

- **API and schema:** `subq-savant-1.4` over the OpenAI-compatible Chat Completions endpoint, `reasoning_effort: low`, strict JSON schema (`response_format: json_schema`).
- **Per-citation output:** paragraph ID, section, verbatim quoted sentence, `substantive` / `passing` / `aware` label, and a short reason. Per paper, it also reports whether the paper acknowledges the problem anywhere, which retracted claim it relies on, and whether it was published before or after the retraction.
- **Built-in verification:** the tool scores every live response against PubMed Central's XML citation tags (recall) and checks whether every returned quote appears word for word in the named paragraph.

## Live benchmark details (15 Dec 2026)

Retracted 2006 XMRV paper (PMID `16609730`) against the 60 most recent open-access papers that cite it. Same model (`subq-savant-1.4`, `reasoning_effort: low`), same prompt instructions, both scored against PubMed Central's citation tags. Token counts come from the API's `usage` object.

| | Long context | Retrieval baseline |
|---|---|---|
| Model calls | 7 (each with all 60 papers) | 60 (one per paper) |
| Input tokens (actual) | 5,965,139 (852,113 per call) | 381,626 |
| Output tokens incl. reasoning | 91,109 | 99,316 |
| **Citing paragraphs found (of 112 tagged)** | **94 (84%)** | **57 (51%)** (retriever only showed 67) |
| Papers with every citing paragraph found | 50 of 60 | 33 of 60 |
| Quotes word for word in named paragraph | 87 of 103 (+11 near-misses, 1 wrong id, 4 not found) | 64 of 74 (+3 near, 3 wrong id, 4 not found) |
| Papers judged to rely on it (`substantive`) | 15 | 10 |
| Papers judged `passing` / `aware` / `not found` | 27 / 14 / 4 | 9 / 18 / 23 |
| Papers acknowledging the problem somewhere | 43 (37 quote-verified) | 30 (11 quote-verified) |
| Model time (sum of calls) | 1,330 s | 1,663 s |
| Cost at $0.10 / $0.50 per 1M tokens | $0.642 | $0.088 |

Key observations from the live run:

- **Long context finds 33 percentage points more citations (84% vs 51%).** The BM25 baseline cannot beat the 67 paragraphs its retriever hands over, and it reports 23 citing papers as `not_cited_in_text` even though every one of the 60 papers cites the retracted work.
- **Output chunking still matters at 60 papers.** The first 852K-token call reported on 10 of the 60 papers and stopped (`finish_reason: stop`, 9,687 of 90,000 allowed output tokens), finding 13 of 13 citing paragraphs on those 10 papers (baseline found 11 of 13). We re-queried with the same full context for the remaining papers 10 at a time (`--fill-missing 10`). One follow-up answered about the wrong batch, so it took 6 follow-ups in total.
- **Quotes hold up under strict checks.** Most "near-misses" are citation-marker formatting differences where the model writes `[2]` and the XML text has `2`. Breakdown: [`examples/audit-16609730/quote_audit.json`](examples/audit-16609730/quote_audit.json).
- **Single-paper full-bibliography demo (`PMC4700873`).** Whole paper + both retracted dossiers + 10 other cited full texts = 80,871 input tokens in one call. Long context found 100% of tagged citing paragraphs for both retracted references (3 of 3 and 1 of 1), with all 4 quotes verbatim. The baseline found 2 of 3 and 1 of 1.

Full run output: [`examples/audit-16609730.live-run.txt`](examples/audit-16609730.live-run.txt). Every API call with exact token usage: [`examples/audit-16609730/calls.jsonl`](examples/audit-16609730/calls.jsonl). Reproduce with `./scripts/run_demo.sh`, then `python3 scripts/summary.py` and `python3 scripts/quote_audit.py`.

![Live benchmark results card](media/results-card.png)

Dry-run logs: [`examples/audit-16609730.dry-run.txt`](examples/audit-16609730.dry-run.txt), [`examples/demo-PMC4700873.dry-run.txt`](examples/demo-PMC4700873.dry-run.txt), [`examples/demo-PMC4700873-full.dry-run.txt`](examples/demo-PMC4700873-full.dry-run.txt), [`examples/demo-PMC4460021-full.dry-run.txt`](examples/demo-PMC4460021-full.dry-run.txt).

## Data sources

All inputs are public and require no API keys:

- **Retraction status:** Crossref `updated-by` records (which include the Retraction Watch database) plus PubMed's `Retracted Publication` type and `Retraction in` links via Europe PMC.
- **Full texts:** Europe PMC and NCBI PubMed Central open-access articles. When a retracted paper is not open access, the tool falls back to its abstract and records that in `plan.json` and the prompt.
- **Reproducibility:** HTTP responses cache in `.cache/`, so reruns work with `--offline`. Committed files in `examples/` contain plans, scores, and logs only; third-party article text is rebuilt locally from the cache.

## Limits

- Savant does not always complete a 60-paper report in one output turn (ours stopped after 10 papers). Use `--fill-missing N` and check `papers_reported` in `scores.json`.
- The per-work `overall` label can disagree with the citation list (in the single-paper demo it wrote `not_cited_in_text` while returning 3 valid verbatim citations). Trust the verified citation list and quotes over that summary field.
- Ground-truth recall covers citations tagged in PubMed Central XML. Untagged table citations count as untagged rather than misses.
- Pre-run token estimates assume ~4 characters per token with a 15% safety margin because SubQ does not publish its tokenizer. Actual token counts come from the API response.
- The tool judges how a paper uses a retracted reference. It does not decide whether the citing paper's own conclusions are invalid.
- PDF and plain-text inputs work, but without PubMed Central XML tags there is no automatic recall score.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Runs offline with no network and no API calls: verifies end-to-end dry run on a fixture paper, `--max-cost` budget refusal, and reverse-audit prompt and schema generation.

## License

MIT. Built by [SaneCite](https://sanecite.com) for the Subquadratic Contextmaxxing competition (Best Document Intelligence) with SubQ Savant.
