#!/usr/bin/env bash
# Run every experiment profile in priority order (headline zero-shot results first).
# Optionally waits for an earlier run to finish: WAIT_FOR_LOG=results/quick_run.log
set -u
cd "$(dirname "$0")/.."
export PYTHONIOENCODING=utf-8

if [ -n "${WAIT_FOR_LOG:-}" ]; then
  echo "Waiting for $WAIT_FOR_LOG to finish..."
  until grep -qE "Tables written|Traceback|CalledProcessError" "$WAIT_FOR_LOG" 2>/dev/null; do sleep 60; done
fi

run() { echo; echo "######## $(date '+%F %T')  experiments.py $*"; python scripts/experiments.py "$@" || echo "!! failed: $*"; }

# 1. Zero-shot across ~63 languages (all African languages in SIB-200 + Arabic varieties)
run --profile sib200  --skip few-shot zero+few
# 2. Zero-shot on SMS-like intents, 16 African languages
run --profile injongo --skip few-shot zero+few
# 3. Kinyarwanda: Kirundi -> Kinyarwanda, then few-shot
run --profile kinyarwanda
# 4. Setswana (DSFSI): PuoBERTa vs AfriBERTa vs XLM-R
run --profile setswana
# 5. Few-shot learning curves for SIB-200 and InjongoIntent
run --profile sib200  --skip baseline zero-shot
run --profile injongo --skip baseline zero-shot
echo "######## all done $(date '+%F %T')"
