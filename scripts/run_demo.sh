#!/usr/bin/env bash
# Real (paid) demo run. Needs SUBQ_API_KEY in the environment.
# Our run on 15 Dec 2026: $0.74 at $0.10/$0.50 per 1M tokens (71 calls). The tool stops before any call that could pass --max-cost.
# --resume reuses responses already saved in --out, so a rerun after a dropped connection re-sends only what is missing.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${SUBQ_API_KEY:?set SUBQ_API_KEY first}"

# 1) Reverse mode: the retracted 2006 XMRV paper vs 60 open-access papers that cite it.
#    Long context = 1 call (852K tokens) plus follow-ups (same full context) for papers the first reply skipped.
#    Baseline = 60 retrieval calls. Actual: $0.64 long + $0.09 baseline.
python3 -m retraction_reader --audit-retracted 16609730 --mode both --live --max-cost 2.00 --resume --fill-missing 10 \
  --out results/audit-16609730 --cache .cache

# 2) Single paper: PMC4700873, whole paper + retracted dossiers + its other open-access references.
#    Ceiling ~$0.05.
python3 -m retraction_reader PMC4700873 --with-cited-fulltext --mode both --live --max-cost 0.10 \
  --out results/PMC4700873 --cache .cache
