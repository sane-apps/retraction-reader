# Retraction Reader

**Retraction Reader checks how scientific papers use research that has since been retracted.**
It gives SubQ Savant whole papers, the retracted paper and its retraction notice, all in one request. For every place a retracted work is cited, it reports whether the paper **relies on it**, **mentions it in passing**, or **shows it knows about the problem**, with the exact sentence and where it appears.

Example: a 2015 prostate-cancer study cites a 2006 paper about a virus called XMRV. The 2006 paper was retracted in 2012 after its editors concluded the virus it found was "laboratory-derived". The 2015 study cites it three times. One of those is in its Methods section, where it runs a PCR test "according to the previous published protocol", meaning the retracted paper's. That is real reliance, not a passing mention. In a separate Discussion paragraph, which never repeats the reference number, the study also says XMRV findings "may be a consequence of PCR contamination". Only a reader who sees the whole paper can connect those two facts.

## Why this needs long context

Citation lists already tell you *that* a paper cites retracted work; Retraction Watch and Crossref track that. They cannot tell you *how* it is used, which is the question that matters. Answering it needs three things at once:

1. **Every citation, wherever it is.** Citations of one work are spread across the Introduction, Methods, figure captions and Discussion. They are written as "[19]", as ranges like "17–21", or as "Urisman et al.". The number only makes sense next to the reference list at the end of the paper.
2. **Awareness can sit anywhere.** A paper may admit the problem in a paragraph that never cites the retracted work.
3. **What exactly was retracted.** You need the retraction notice and the retracted paper's own claims to judge whether the claim being relied on is the one that fell.

Retrieval (cutting documents into chunks and fetching the top few) loses exactly these links. We measure that without calling any model. PubMed Central's XML tags every in-text citation, so we know which paragraphs truly cite the retracted work, and we can check whether the retriever hands them over.

**Measured on real data (dry run, no model calls):** we took the retracted 2006 XMRV paper and the 60 most recent open-access papers that cite it. A standard retrieval setup gave the model the top 6 chunks of each citing paper plus the top 4 chunks of the retracted paper. It **missed 45 of the 112 paragraphs that cite the retracted work (60% recall)**, with gaps in 18 of the 60 papers. The model can't judge a citation it never sees. Savant reads all 60 papers in full, **852,113 tokens in one request** (live results below).

## How it uses Savant

| Mode | What goes into one Savant call | Size (our examples) |
|---|---|---|
| Single paper | The whole citing paper (numbered paragraphs + reference list), then for each retracted reference: its retraction notice and its own full text | ~22K tokens |
| Single paper + `--with-cited-fulltext` | The above plus the full text of every other open-access paper it cites (so the model can see if the paper's own sources already undercut the retracted claim) | ~87K–110K tokens |
| Reverse audit `--audit-retracted PMID` | One retracted paper + notice, plus up to N full open-access papers that cite it | 852K tokens for 60 papers (actual); capped by `--context-budget` (default 3.5M of Savant's 4M) |

- Model: `subq-savant-1.4` via the OpenAI-compatible Chat Completions endpoint, `reasoning_effort: low`, structured JSON output (`response_format: json_schema`, strict).
- The answer for each citation: paragraph id, section, the sentence quoted word for word, and a `substantive` / `passing` / `aware` label with a reason. For each paper it also gives whether it acknowledges the problem anywhere, which retracted claim it relies on, and whether the citing paper was published before or after the retraction.
- The tool checks the answer itself. It compares the paragraphs found with PubMed Central's citation tags (recall) and checks that every quote appears word for word in the paragraph it names.

## Baseline (short-context retrieval, same model)

`--mode baseline` runs the usual retrieval setup with the same model and the same instructions. It cuts each document into ~400-token chunks, ranks them with BM25 (a standard keyword-ranking method). The query uses the retracted paper's title, first-author surname and reference number. It sends the top 6 chunks of the citing paper plus the top 4 chunks of the retracted work, one call per citing paper. `--mode both` runs both and scores them the same way.

## Install and run

Python 3.10+, no dependencies. `pdftotext` (poppler) is only needed for PDF input.

```bash
git clone <repo> && cd retraction-reader

# Dry run (default): finds retracted references, builds every prompt, counts tokens, prices it. No model call.
python3 -m retraction_reader PMC4700873
python3 -m retraction_reader PMC4700873 --with-cited-fulltext
python3 -m retraction_reader --audit-retracted 16609730          # one retracted paper vs 60 citing papers

# Your own file: JATS XML, PDF or plain text
python3 -m retraction_reader paper.pdf

# Real run (needs a SubQ API key). Refuses if the worst-case cost is above --max-cost.
export SUBQ_API_KEY=...
python3 -m retraction_reader --audit-retracted 16609730 --mode both --live --fill-missing 10 --max-cost 2.00
```

Outputs go to `--out` (default `out/`): `plan.json` (retracted works, citation locations, token counts, cost), `prompt_long.json` and `prompt_baseline.json` (the exact requests), and after a live run `results.json` and the raw API responses.

**Cost** is estimated at ~4 characters per token, with SubQ Savant prices of $0.10 per 1M input tokens and $0.50 per 1M output tokens (reasoning counts as output), plus a 15% margin. "Ceiling" assumes the model uses every allowed output token. The real token counts come back from the API and are reported after a live run.

## Where the data comes from (all public)

- **Retraction status:** Crossref's `updated-by` records, which include the Retraction Watch database, plus PubMed's "Retracted Publication" type and "Retraction in" links, via Europe PMC.
- **Full texts:** Europe PMC and NCBI PubMed Central, open-access articles only. When a retracted paper is not open access, the tool uses its abstract and says so in the prompt and the plan.
- No API keys are needed for any of this. Responses are cached in `.cache/`, so reruns are reproducible and can run `--offline`.

The demo files in `examples/` contain only our plans and dry-run logs. The full prompts contain third-party article text under various licenses, so they are not committed; the tool rebuilds them in seconds from the cache.

## Results (live run, 15 Dec 2026)

Retracted 2006 XMRV paper (PMID 16609730) against the 60 most recent open-access papers that cite it. Same model (`subq-savant-1.4`, `reasoning_effort: low`), same instructions, both scored against PubMed Central's citation tags. Token counts are the API's own `usage` numbers.

| | Long context | Retrieval baseline |
|---|---|---|
| Model calls | 7 (each with all 60 papers) | 60 (one per paper) |
| Input tokens (actual) | 5,965,139 (852,113 per call) | 381,626 |
| Output tokens incl. reasoning | 91,109 | 99,316 |
| **Citing paragraphs found (of 112 tagged)** | **94 (84%)** | **57 (51%)**; the retriever only showed it 67 |
| Papers with every citing paragraph found | 50 of 60 | 33 of 60 |
| Quotes word for word in the paragraph named | 87 of 103 (+11 near-misses, 1 wrong paragraph id, 4 not found) | 64 of 74 (+3 near, 3 wrong id, 4 not found) |
| Papers judged to rely on it (substantive) | 15 | 10 |
| Papers judged passing / aware / no citation found | 27 / 14 / 4 | 9 / 18 / 23 |
| Papers that acknowledge the problem somewhere | 43 (37 with a quote that checks out) | 30 (11 with a quote that checks out) |
| Model time (sum of calls) | 1,330 s | 1,663 s |
| Cost at $0.10 / $0.50 per 1M tokens | $0.642 | $0.088 |

What this shows, plainly:

- **Long context finds far more of the citations** (84% vs 51%). The baseline cannot do better than the 67 paragraphs its retriever hands over, and it reports 23 papers as "no citation found" when every one of them cites the retracted work.
- **It did not happen in one call.** The first long-context call (all 60 papers, 852K tokens) reported on only 10 papers and stopped (`finish_reason: stop`, 9,687 of 90,000 allowed output tokens). On those 10 papers it found 13 of 13 citing paragraphs (the baseline found 11 of 13). We then asked again, with the same full context, for the missing papers 10 at a time (`--fill-missing 10`). One of those follow-ups answered about the wrong papers, so it took 6 follow-ups in all.
- **Long context costs more**: 15.6 times the input tokens of the baseline, about $0.64 vs $0.09 at the prices above. (SubQ's models page listed Savant 1.4 as free in preview when we checked on 15 Dec 2026, so the dollar figures are what it would cost at $0.10 / $0.50.)
- Quotes: "near-misses" are almost all citation-marker formatting (the model writes "[2]" where the XML text has "2"). Breakdown: [`examples/audit-16609730/quote_audit.json`](examples/audit-16609730/quote_audit.json).
- The "acknowledges the problem" counts are the model's own judgment; we only check that its supporting quote exists.

Single-paper demo (PMC4700873, whole paper + both retracted dossiers + 10 other cited full texts, 80,871 input tokens in one call): long context found every tagged citing paragraph for both retracted references (3 of 3 and 1 of 1), with all 4 quotes word for word. The baseline found 2 of 3 and 1 of 1.

Full run output: [`examples/audit-16609730.live-run.txt`](examples/audit-16609730.live-run.txt). Every API call with its tokens: [`examples/audit-16609730/calls.jsonl`](examples/audit-16609730/calls.jsonl). Reproduce: `./scripts/run_demo.sh`, then `python3 scripts/summary.py` and `python3 scripts/quote_audit.py`.

![Results](media/results-card.png)

Dry-run logs: [`examples/audit-16609730.dry-run.txt`](examples/audit-16609730.dry-run.txt), [`examples/demo-PMC4700873.dry-run.txt`](examples/demo-PMC4700873.dry-run.txt), [`examples/demo-PMC4700873-full.dry-run.txt`](examples/demo-PMC4700873-full.dry-run.txt), [`examples/demo-PMC4460021-full.dry-run.txt`](examples/demo-PMC4460021-full.dry-run.txt).

## Limits

- Savant does not always finish a 60-paper report in one reply (ours stopped after 10 papers). `--fill-missing N` re-asks for the skipped papers with the same full context; check `papers_reported` in the scores.
- The per-work `overall` label is not always consistent with the citations listed (in the single-paper demo it said `not_cited_in_text` while listing 3 correct citations). Trust the citation list and quotes over that one label.
- The ground truth only covers citations that PubMed Central tagged. A few papers cite the work only in untagged tables; those count as "not tagged", not as misses.
- Token counts before a live run are estimates (SubQ does not publish its tokenizer).
- The tool judges how a paper *uses* a retracted work. It does not decide whether the citing paper's own conclusions are wrong.
- PDF and plain-text input works, but without PubMed Central tags there is no automatic recall score.
- XML is parsed with Python's standard library, which does not resolve external entities. Inputs are publisher XML from Europe PMC/NCBI or your own files.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Offline, no network, no model: an end-to-end dry run on a small invented paper, a check that live mode refuses when over budget, and reverse-mode prompt and schema checks.

## License

MIT. Built for the Subquadratic Contextmaxxing competition (Best Document Intelligence) with SubQ Savant.
