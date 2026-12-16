#!/bin/bash
cd /home/wonyo/P_project || exit 1
AB=hyllfuzz/agent/AutoBug/autobug
OUT=/home/wonyo/measure/outcome_full
echo "START $(date)" > "$OUT/full.log"
run() { # target subj src args run
  local t=$1 subj=$2 src=$3 args=$4 r=$5
  echo "=== $t/$r $(date) ===" >> "$OUT/full.log"
  python3 hyllfuzz/agent/tools/llm_input_outcome.py results/$t/$r \
    --subject "$subj" --source-dir "$src" --analyzer "$AB" --args "$args" --jobs 6 \
    --tsv "$OUT/${t}_$(echo $r|tr / _).tsv" 2>&1 | grep -E "LLM calls|^  exact|^  incidental|^  failed|not counted" >> "$OUT/full.log"
}
for r in smart/m5_01 smart/m5_02 smart/m5_03 smart/m5_04 smart/m5_05 hyllfuzz/01 hyllfuzz/02 hyllfuzz/03 hyllfuzz/04 hyllfuzz/05; do
  run mujs hyllfuzz/agent/AutoBug/mujs.autotrace /subjects/mujs-ori "@@" "$r"
done
for r in smart/m5_01 smart/m5_02 smart/m5_03 smart/m5_04 smart/m5_05 hyllfuzz/01 hyllfuzz/02 hyllfuzz/03 hyllfuzz/04 hyllfuzz/05; do
  run jq hyllfuzz/agent/AutoBug/jq.autotrace /subjects/jq-ori ". @@" "$r"
done
echo "ALL DONE $(date)" >> "$OUT/full.log"
