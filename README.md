# Retraction Reader

Retraction Reader is an open-source whole-paper citation auditor built by [SaneCite](https://sanecite.com) on SubQ Savant to expose published scientific papers that continue to rely on retracted research.

![Retraction Reader demo](media/demo.gif)

SaneCite already operates a public audit of how the scientific literature cites retracted work, having harvested 159,414 reachable retracted-citation pairs and read all 86,625 extracted citation contexts through SubQ Savant 1.4 with zero errors. Across that production corpus, Savant labelled 34,227 citations as relying substantively on retracted research (auditor-only labels, not census results; see the calibration row below). Retraction Reader extends that capability to complete documents by loading a retracted study, its retraction notice, and up to 60 full open-access citing papers into a single 852,113-token Savant request. We are scaling this whole-paper workflow across the open-access literature so editors, peer reviewers, and researchers can inspect every citation of a retracted paper in one reproducible pass.

## Production scale and live benchmark results

SaneCite verified SubQ Savant 1.4 (`subq-savant-1.4`, `reasoning_effort: low`) across both our 60-paper whole-document benchmark in this repository and our 86,625-context production audit of the open-access literature.

### Whole-paper head-to-head benchmark (15 Dec 2026)

In this live benchmark, we audited the retracted 2006 XMRV prostate-cancer study (PMID `16609730`, DOI `10.1371/journal.ppat.0020025`, retracted 2012-09-18) against the 60 most recent open-access papers that cite it. Both runs used the same model, the same instructions, and ground-truth citation tags from PubMed Central XML.

| Metric | Savant long context | BM25 retrieval baseline |
|---|---|---|
| Input scope | Retracted paper + notice + 60 full citing papers | Same 60 papers, top 6 citing + top 4 retracted chunks |
| Actual input tokens per call | **852,113** (all 60 papers in one context) | 6,360 average across 60 separate calls |
| Citing paragraphs found (of 112 PMC-tagged) | **94 (84%)** | 57 (51%) |
| Papers with 100% citation recall | **50 of 60** | 33 of 60 |
| Papers whose summary label says not cited in text | **4 of 60** | 23 of 60 (10 of these list the citation anyway) |
| Papers with quote-verified problem awareness | **37 papers** | 11 papers |
| Verbatim quotes verified in named paragraph | **87 of 103** | 64 of 74 |
| Total model time | **1,330 s** | 1,663 s |
| Paid cost | **$0** ($0.6421 at $0.10 / $0.50 per 1M list rates) | $0 ($0.0878 at list rates) |

Whole-paper context lifted citation recall by 33 percentage points over chunked retrieval and ran faster in total wall-clock model time. In the retrieval baseline, the BM25 retriever dropped 45 of the 112 ground-truth citing paragraphs before the model read a single word, leaving gaps in 18 of the 60 papers. The baseline's summary label said `not_cited_in_text` for 23 papers, but in 10 of those its own citation list included the citation (in 7 it had found every citing paragraph), so that label is not reliable on its own. Loading all 60 papers into one 852,113-token Savant context eliminated that retrieval bottleneck and raised quote-verified awareness detection from 11 papers to 37 papers.

In our single-paper full-bibliography run on `PMC4700873`, Retraction Reader loaded the citing paper, both retracted dossiers, and 10 additional cited full texts into a single 80,871-token Savant call. Savant recovered 100% of tagged citations for both retracted references (3 of 3 and 1 of 1) with all 4 quotes verified verbatim, while the retrieval baseline dropped one of the three citations for the primary retracted work.

![Live benchmark results card](media/results-card.png)

### SaneCite production corpus on SubQ Savant 1.4

| Metric | Verified result |
|---|---|
| Reachable retracted-citation pairs harvested | **159,414** |
| Citation contexts read by Savant 1.4 | **86,625 of 86,625** across 54,127 pairs |
| Completed status and error rate | **0 errors** (all 86,625 rows completed) |
| Total tokens processed | **152.4M** (102,965,968 input + 49,436,601 output) |
| Classification breakdown | **34,227 substantive (39.5%)** (auditor-only labels, not census results), 47,624 perfunctory (55.0%), 2,271 aware (2.6%), 2,503 unclear (2.9%) |
| Calibration set (`confirm_v33`, 150 pairs) | **142 of 150 (94.7%)** run 1, **141 of 150 (94.0%)** run 2. Both runs scored substantive 53/57, below the 55/57 floor of the primary bar, so these rows are auditor-only labels. |
| Agreement with SaneCite first reader (51,949 resolved rows) | **86.5%** (44,925 agreed; 36,688 passed strict verbatim quote checks) |
| Paid cost | **$0** (86,126 read in the free preview window; 499 finished on existing preview credit) |

## Verified findings from primary publisher XML

Every finding below was confirmed directly against PubMed Central XML or the publisher's text, Crossref retraction records, and the saved Savant outputs in this repository. Per-paper results for the 60-paper run: [`examples/audit-16609730/per_paper_verdicts.md`](examples/audit-16609730/per_paper_verdicts.md).

1. **A 2019 oncology review cited a retracted virus paper as established evidence seven years after its retraction.**
   In *World Journal of Oncology* ([PMC6497009](https://pmc.ncbi.nlm.nih.gov/articles/PMC6497009/), DOI `10.14740/wjon1191`), the authors cited Urisman et al. 2006 (PMID `16609730`, DOI `10.1371/journal.ppat.0020025`), which editors retracted on 2012-09-18 after concluding that the reported XMRV retrovirus was laboratory contamination. In paragraph `P035` under *Etiology and Risk Factors*, the 2019 review writes: `"Of note, analysis of human prostate cancer samples from patients with RNASEL mutations showed the presence of retrovirus unveiling the importance of antiviral defenses to prostate cancer development [59]."` Savant long context found this citation and classified it as `substantive`. The retrieval baseline also quoted the sentence and classified it as `substantive`, but its summary label for the paper said `not_cited_in_text`, which contradicts its own citation list.

2. **A 2015 prostate-cancer study relied on a retracted PCR protocol in Methods while acknowledging contamination in an unlinked Discussion paragraph.**
   In [PMC4700873](https://pmc.ncbi.nlm.nih.gov/articles/PMC4700873/) (DOI `10.5812/ircmj.19439`), the authors cited the retracted 2006 XMRV paper in paragraphs `P009`, `P015`, and `P031`, running their real-time PCR assay in Methods (`P015`) according to the retracted paper's protocol. Later in the Discussion, in a paragraph that never repeats reference number `(19)`, the authors wrote that XMRV findings `"may be a consequence of PCR contamination"`. Reading the entire paper in one context allowed Savant to capture all three citations and link the Methods reliance to the Discussion caveat, whereas the retrieval baseline found only one of the three (`P031`), and its summary label still said `not_cited_in_text`.

3. **An October 2024 plant-biology study followed a protocol from a paper retracted nine years earlier.**
   In SaneCite's 86,625-context production run on Savant 1.4, an October 2024 *Phytopathology Research* study (DOI `10.1186/s42483-024-00273-6`) performed its *Agrobacterium* infiltration assay `"using a previously described method (Brigneti et al. 1998)"`, relying on DOI `10.1093/emboj/17.22.6739` nine years after its 2015-08-18 retraction.

## Why whole-document context solves citation auditing

Standard citation indexes show that one paper references another, yet determining whether a study actually depends on discredited science requires reading the full citing paper alongside the retracted paper and its retraction notice in the same context window. Citations to a retracted work are scattered across Introductions, Methods sections, figure captions, and reference ranges that resolve only against the bibliography at the end of the article. An acknowledgment of a retraction or contamination frequently appears in a separate Discussion paragraph that never repeats the citation marker. Chunking papers for BM25 retrieval severs those connections before the model runs, while Savant's 4M-token context window keeps every paragraph, bibliography entry, and retraction notice intact in one pass.

## Run Retraction Reader

Retraction Reader runs on Python 3.10+ with zero external dependencies, using public Crossref, Europe PMC, and NCBI PubMed Central data without requiring any data-source API keys. Install `pdftotext` from poppler if you want to audit local PDF files.

### Quick start

```bash
git clone https://github.com/sane-apps/retraction-reader.git && cd retraction-reader

# No API key needed. Prints the retracted references, where they are cited, token counts and what the retriever misses.
python3 -m retraction_reader PMC4700873
```

Verbatim output from `python3 -m retraction_reader PMC4700873`:

```text
Loading PMC4700873 ...
Checking references against Crossref (Retraction Watch data) and Europe PMC ...
  retracted: [19] Identification of a novel Gammaretrovirus in prostate tumors of patients homozyg (PubMed/Europe PMC: 'Retracted Publication'; Crossref/Retraction Watch: retraction; Crossref (publisher): retraction)
  retracted: [22] XMRV is present in malignant prostatic epithelium and is associated with prostat (PubMed/Europe PMC: 'Retracted Publication'; Crossref/Retraction Watch: retraction; Crossref (publisher): retraction)

Paper: Xenotropic Murine Leukemia Virus-Related Virus and RNase L R462Q Variants in Iranian Patients With Sporadic Prostate Cancer (2015) 10.5812/ircmj.19439
  36 paragraphs, 36 references

Retracted works cited: 2
  RW1 = ref [19] Identification of a novel Gammaretrovirus in prostate tumors of patients homozygous for R4
      retracted 2012-09-18; flagged by PubMed/Europe PMC: 'Retracted Publication'; Crossref/Retraction Watch: retraction; Crossref (publisher): retraction
      notice: Europe PMC open-access full text (PMC3445601); paper text: open-access full text (PMC1434790)
      cited in paragraphs (PMC tags, hidden from the model): P009, P015, P031
  RW2 = ref [22] XMRV is present in malignant prostatic epithelium and is associated with prostate cancer, 
      retracted 2014-08-11; flagged by PubMed/Europe PMC: 'Retracted Publication'; Crossref/Retraction Watch: retraction; Crossref (publisher): retraction
      notice: metadata only; paper text: abstract only (full text not open access)
      cited in paragraphs (PMC tags, hidden from the model): P009

LONG CONTEXT (one Savant call, whole paper + every dossier):
  input ~22,330 tokens (estimate, ~4 chars/token)
  cost: expected $0.0049, ceiling $0.0141

RETRIEVAL BASELINE (top-6 citing-paper + top-4 retracted-work chunks of ~400 tokens, one call per work):
  input ~10,175 tokens over 2 calls
  cost: expected $0.0058, ceiling $0.0242
  RW1: retriever handed over 2/3 citing paragraphs (recall 67%) -> missing P015
  RW2: retriever handed over 1/1 citing paragraphs (recall 100%) -> missing none

Prompts and plan saved in out/ (network calls this run: 0)

DRY RUN: nothing was sent to SubQ. Add --live to run it.
```

### Other modes

```bash
# Reverse audit (dry run): one retracted paper vs up to 60 citing papers.
python3 -m retraction_reader --audit-retracted 16609730

# Include every other open-access paper cited in the bibliography, or audit a local file.
python3 -m retraction_reader PMC4700873 --with-cited-fulltext
python3 -m retraction_reader paper.pdf

# Live run on SubQ Savant 1.4 with a strict cost guard.
export SUBQ_API_KEY=...
python3 -m retraction_reader --audit-retracted 16609730 --mode both --live --fill-missing 10 --max-cost 2.00
```

Every run writes structured outputs into `--out` (default `out/`), including `plan.json`, `prompt_long.json`, `prompt_baseline.json`, and after a live run `results.json` plus raw API responses. Retraction Reader queries `subq-savant-1.4` through the OpenAI-compatible Chat Completions endpoint with `reasoning_effort: low` and strict JSON schema enforcement, returning each citing paragraph ID, section, verbatim quoted sentence, `substantive` / `passing` / `aware` classification, and reasoning. Built-in verification scores every live output against PubMed Central's XML citation tags and confirms verbatim quote matches against the named paragraphs.

## Reproducible artifacts and tests

All live benchmark outputs, API call logs, and dry-run plans are committed in this repository:

- Live benchmark summary: [`examples/audit-16609730.live-run.txt`](examples/audit-16609730.live-run.txt)
- Per-call token usage log: [`examples/audit-16609730/calls.jsonl`](examples/audit-16609730/calls.jsonl)
- Verbatim quote verification: [`examples/audit-16609730/quote_audit.json`](examples/audit-16609730/quote_audit.json)
- Reproduction scripts: `./scripts/run_demo.sh`, `python3 scripts/summary.py`, and `python3 scripts/quote_audit.py`

Run the offline unit test suite with zero network or API calls:

```bash
python3 -m unittest discover -s tests -v
```

## License

Retraction Reader is released under the MIT License by [SaneCite](https://sanecite.com) for the Subquadratic Contextmaxxing competition (Best Document Intelligence).
