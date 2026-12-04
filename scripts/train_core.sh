#!/usr/bin/env bash
# CPU-friendly core set: the zero-shot adapters that give the GUI the widest coverage.
#   SIB-200 (63 languages incl. Arabic), InjongoIntent (40 SMS-like intents), Kirundi -> Kinyarwanda.
set -u
cd "$(dirname "$0")/.."
export PYTHONIOENCODING=utf-8
PY="${PYTHON:-python}"
run() { echo; echo "######## $(date '+%F %T')  run.py $*"; "$PY" scripts/run.py "$@" || echo "!! failed: $*"; }

run zero-shot --dataset sib200  --model xlmr      --source eng_Latn --targets @africa+arabic --epochs 5 --save-dir adapters/xlmr_eng_Latn_s42
run zero-shot --dataset sib200  --model afriberta --source swh_Latn --targets @africa+arabic --epochs 5 --save-dir adapters/afriberta_swh_Latn_s42
run zero-shot --dataset injongo --model xlmr      --source eng      --targets @africa        --epochs 3 --save-dir adapters/xlmr_eng_s42
run zero-shot --dataset injongo --model afriberta --source swa      --targets @africa        --epochs 3 --save-dir adapters/afriberta_swa_injongo_s42
run zero-shot --dataset kinnews --model afriberta --source kir      --targets kin --max-steps 300 --max-test 1000 --save-dir adapters/afriberta_kir_s42
run baseline  --dataset sib200  --targets kin_Latn zul_Latn wol_Latn ary_Arab arb_Arab --shots 5 10 20 all --seeds 1 2 3
run baseline  --dataset injongo --targets kin wol zul --shots 5 10 20 all --seeds 1 2
run report
echo "######## all done $(date '+%F %T')"
