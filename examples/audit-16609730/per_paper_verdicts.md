# Per-paper results: retracted Urisman et al. 2006 (PMID 16609730) vs its 60 newest open-access citing papers

From the saved live run of 15 Dec 2026 (`subq-savant-1.4`, `reasoning_effort: low`): `scores.json` (labels and recall against PMC citation tags) and the saved model responses. Recall is the share of PMC-tagged citing paragraphs the run found; blank means the paper had no PMC-tagged citing paragraph. "Acknowledges" is the model's own `acknowledges_problem_anywhere` answer (long context: 37 of its 43 yes answers have a word-for-word quote; see `quote_audit.json`). Labels are model output, not human-checked findings.

| Paper | PMCID | Year | Tagged citing paragraphs | Long-context label | Baseline label | Long-context recall | Baseline recall | Acknowledges (long / baseline) |
|---|---|---|---|---|---|---|---|---|
| D01 | [PMC4174252](https://pmc.ncbi.nlm.nih.gov/articles/PMC4174252/) | 2014 | 1 | not_cited_in_text | substantive | 100% | 100% | yes / no |
| D02 | [PMC5439170](https://pmc.ncbi.nlm.nih.gov/articles/PMC5439170/) | 2017 | 2 | aware | aware | 100% | 100% | yes / yes |
| D03 | [PMC5342076](https://pmc.ncbi.nlm.nih.gov/articles/PMC5342076/) | 2016 | 2 | substantive | not_cited_in_text | 100% | 100% | no / no |
| D04 | [PMC4700873](https://pmc.ncbi.nlm.nih.gov/articles/PMC4700873/) | 2015 | 3 | substantive | not_cited_in_text | 100% | 33% | yes / no |
| D05 | [PMC4236736](https://pmc.ncbi.nlm.nih.gov/articles/PMC4236736/) | 2014 | 1 | passing | aware | 100% | 100% | yes / yes |
| D06 | [PMC7398426](https://pmc.ncbi.nlm.nih.gov/articles/PMC7398426/) | 2020 | 1 | aware | aware | 100% | 100% | yes / yes |
| D07 | [PMC4460021](https://pmc.ncbi.nlm.nih.gov/articles/PMC4460021/) | 2015 | 1 | passing | aware | 100% | 100% | yes / yes |
| D08 | [PMC3950186](https://pmc.ncbi.nlm.nih.gov/articles/PMC3950186/) | 2014 | 1 | aware | aware | 100% | 100% | yes / yes |
| D09 | [PMC8036441](https://pmc.ncbi.nlm.nih.gov/articles/PMC8036441/) | 2021 | 1 | passing | substantive | 100% | 100% | no / no |
| D10 | [PMC4172075](https://pmc.ncbi.nlm.nih.gov/articles/PMC4172075/) | 2014 | 0 | passing | not_cited_in_text |  |  | no / no |
| D11 | [PMC6363603](https://pmc.ncbi.nlm.nih.gov/articles/PMC6363603/) | 2019 | 1 | passing | substantive | 100% | 100% | yes / yes |
| D12 | [PMC6497009](https://pmc.ncbi.nlm.nih.gov/articles/PMC6497009/) | 2019 | 1 | substantive | not_cited_in_text | 100% | 100% | no / no |
| D13 | [PMC6142885](https://pmc.ncbi.nlm.nih.gov/articles/PMC6142885/) | 2018 | 1 | passing | not_cited_in_text | 100% | 0% | yes / no |
| D14 | [PMC3979645](https://pmc.ncbi.nlm.nih.gov/articles/PMC3979645/) | 2014 | 1 | passing | aware | 100% | 100% | yes / yes |
| D15 | [PMC4865503](https://pmc.ncbi.nlm.nih.gov/articles/PMC4865503/) | 2016 | 1 | passing | aware | 100% | 100% | yes / yes |
| D16 | [PMC10380833](https://pmc.ncbi.nlm.nih.gov/articles/PMC10380833/) | 2023 | 1 | passing | passing | 100% | 100% | no / no |
| D17 | [PMC6167797](https://pmc.ncbi.nlm.nih.gov/articles/PMC6167797/) | 2018 | 1 | passing | passing | 100% | 100% | yes / yes |
| D18 | [PMC5341860](https://pmc.ncbi.nlm.nih.gov/articles/PMC5341860/) | 2016 | 1 | passing | not_cited_in_text | 100% | 0% | no / no |
| D19 | [PMC3974770](https://pmc.ncbi.nlm.nih.gov/articles/PMC3974770/) | 2014 | 1 | substantive | substantive | 100% | 100% | no / no |
| D20 | [PMC11432233](https://pmc.ncbi.nlm.nih.gov/articles/PMC11432233/) | 2024 | 1 | substantive | substantive | 100% | 100% | no / no |
| D21 | [PMC3274504](https://pmc.ncbi.nlm.nih.gov/articles/PMC3274504/) | 2012 | 1 | passing | not_cited_in_text | 100% | 0% | no / no |
| D22 | [PMC7097291](https://pmc.ncbi.nlm.nih.gov/articles/PMC7097291/) | 2012 | 1 | passing | not_cited_in_text | 100% | 0% | yes / no |
| D23 | [PMC3245923](https://pmc.ncbi.nlm.nih.gov/articles/PMC3245923/) | 2012 | 3 | substantive | aware | 100% | 67% | yes / yes |
| D24 | [PMC4226024](https://pmc.ncbi.nlm.nih.gov/articles/PMC4226024/) | 2013 | 3 | substantive | substantive | 33% | 33% | yes / yes |
| D25 | [PMC3278456](https://pmc.ncbi.nlm.nih.gov/articles/PMC3278456/) | 2012 | 3 | passing | passing | 100% | 33% | yes / yes |
| D26 | [PMC3304419](https://pmc.ncbi.nlm.nih.gov/articles/PMC3304419/) | 2012 | 3 | substantive | aware | 100% | 33% | yes / yes |
| D27 | [PMC3684831](https://pmc.ncbi.nlm.nih.gov/articles/PMC3684831/) | 2013 | 1 | aware | aware | 100% | 100% | yes / yes |
| D28 | [PMC3250474](https://pmc.ncbi.nlm.nih.gov/articles/PMC3250474/) | 2012 | 2 | passing | not_cited_in_text | 100% | 0% | yes / no |
| D29 | [PMC3603208](https://pmc.ncbi.nlm.nih.gov/articles/PMC3603208/) | 2013 | 1 | passing | passing | 100% | 100% | yes / no |
| D30 | [PMC3683812](https://pmc.ncbi.nlm.nih.gov/articles/PMC3683812/) | 2013 | 1 | aware | aware | 100% | 100% | yes / yes |
| D31 | [PMC3564811](https://pmc.ncbi.nlm.nih.gov/articles/PMC3564811/) | 2013 | 1 | passing | not_cited_in_text | 100% | 0% | yes / no |
| D32 | [PMC4008767](https://pmc.ncbi.nlm.nih.gov/articles/PMC4008767/) | 2014 | 4 | aware | aware | 50% | 50% | yes / yes |
| D33 | [PMC4433726](https://pmc.ncbi.nlm.nih.gov/articles/PMC4433726/) | 2014 | 1 | passing | passing | 100% | 100% | no / no |
| D34 | [PMC3560155](https://pmc.ncbi.nlm.nih.gov/articles/PMC3560155/) | 2013 | 5 | aware | aware | 60% | 40% | yes / yes |
| D35 | [PMC3711054](https://pmc.ncbi.nlm.nih.gov/articles/PMC3711054/) | 2013 | 1 | passing | not_cited_in_text | 100% | 0% | no / no |
| D36 | [PMC3563072](https://pmc.ncbi.nlm.nih.gov/articles/PMC3563072/) | 2013 | 1 | substantive | not_cited_in_text | 100% | 0% | no / no |
| D37 | [PMC3681559](https://pmc.ncbi.nlm.nih.gov/articles/PMC3681559/) | 2013 | 1 | substantive | not_cited_in_text | 100% | 0% | yes / yes |
| D38 | [PMC7102788](https://pmc.ncbi.nlm.nih.gov/articles/PMC7102788/) | 2013 | 1 | passing | passing | 100% | 100% | no / no |
| D39 | [PMC3772927](https://pmc.ncbi.nlm.nih.gov/articles/PMC3772927/) | 2013 | 3 | substantive | aware | 100% | 33% | yes / yes |
| D40 | [PMC3644861](https://pmc.ncbi.nlm.nih.gov/articles/PMC3644861/) | 2012 | 0 | passing | not_cited_in_text |  |  | yes / no |
| D41 | [PMC3466230](https://pmc.ncbi.nlm.nih.gov/articles/PMC3466230/) | 2012 | 2 | passing | substantive | 50% | 100% | yes / yes |
| D42 | [PMC7106550](https://pmc.ncbi.nlm.nih.gov/articles/PMC7106550/) | 2012 | 1 | passing | not_cited_in_text | 100% | 100% | no / no |
| D43 | [PMC3407105](https://pmc.ncbi.nlm.nih.gov/articles/PMC3407105/) | 2012 | 2 | substantive | aware | 100% | 50% | yes / yes |
| D44 | [PMC3423011](https://pmc.ncbi.nlm.nih.gov/articles/PMC3423011/) | 2012 | 4 | substantive | not_cited_in_text | 100% | 0% | yes / no |
| D45 | [PMC3306368](https://pmc.ncbi.nlm.nih.gov/articles/PMC3306368/) | 2012 | 1 | passing | aware | 100% | 100% | yes / yes |
| D46 | [PMC3357399](https://pmc.ncbi.nlm.nih.gov/articles/PMC3357399/) | 2012 | 2 | passing | aware | 100% | 100% | yes / no |
| D47 | [PMC3314598](https://pmc.ncbi.nlm.nih.gov/articles/PMC3314598/) | 2012 | 4 | substantive | substantive | 100% | 50% | yes / yes |
| D48 | [PMC3475449](https://pmc.ncbi.nlm.nih.gov/articles/PMC3475449/) | 2012 | 1 | substantive | aware | 100% | 100% | yes / yes |
| D49 | [PMC3313918](https://pmc.ncbi.nlm.nih.gov/articles/PMC3313918/) | 2012 | 1 | passing | not_cited_in_text | 100% | 100% | yes / yes |
| D50 | [PMC7102772](https://pmc.ncbi.nlm.nih.gov/articles/PMC7102772/) | 2012 | 1 | passing | not_cited_in_text | 100% | 100% | yes / yes |
| D51 | [PMC3376128](https://pmc.ncbi.nlm.nih.gov/articles/PMC3376128/) | 2012 | 1 | aware | not_cited_in_text | 100% | 0% | yes / no |
| D52 | [PMC7110547](https://pmc.ncbi.nlm.nih.gov/articles/PMC7110547/) | 2011 | 1 | not_cited_in_text | passing | 100% | 100% | no / no |
| D53 | [PMC3445615](https://pmc.ncbi.nlm.nih.gov/articles/PMC3445615/) | 2012 | 17 | aware | substantive | 53% | 12% | yes / yes |
| D54 | [PMC3353987](https://pmc.ncbi.nlm.nih.gov/articles/PMC3353987/) | 2012 | 4 | aware | substantive | 75% | 50% | yes / no |
| D55 | [PMC3353939](https://pmc.ncbi.nlm.nih.gov/articles/PMC3353939/) | 2012 | 1 | aware | not_cited_in_text | 100% | 100% | yes / no |
| D56 | [PMC3439922](https://pmc.ncbi.nlm.nih.gov/articles/PMC3439922/) | 2012 | 1 | not_cited_in_text | not_cited_in_text | 0% | 0% | no / no |
| D57 | [PMC3081078](https://pmc.ncbi.nlm.nih.gov/articles/PMC3081078/) | 2011 | 1 | not_cited_in_text | not_cited_in_text | 100% | 100% | no / no |
| D58 | [PMC3282701](https://pmc.ncbi.nlm.nih.gov/articles/PMC3282701/) | 2012 | 1 | aware | not_cited_in_text | 100% | 100% | yes / yes |
| D59 | [PMC3482229](https://pmc.ncbi.nlm.nih.gov/articles/PMC3482229/) | 2012 | 1 | aware | passing | 100% | 100% | yes / yes |
| D60 | [PMC3353988](https://pmc.ncbi.nlm.nih.gov/articles/PMC3353988/) | 2012 | 5 | aware | passing | 80% | 40% | yes / yes |
