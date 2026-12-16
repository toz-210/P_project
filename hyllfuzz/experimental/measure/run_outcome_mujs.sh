#!/bin/bash
cd ~/P_project
AT=hyllfuzz/agent/AutoBug/mujs.autotrace
SRC=/subjects/mujs-ori
AB=hyllfuzz/agent/AutoBug/autobug
OUT=~/measure/outcome
for r in smart/m5_01 smart/m5_02 smart/m5_03 hyllfuzz/01 hyllfuzz/02 hyllfuzz/03; do
  tag=$(echo $r | tr "/" "_")
  echo "=== $r $(date) ===" >> $OUT/mujs.log
  python3 hyllfuzz/agent/tools/llm_input_outcome.py results/mujs/$r \
    --subject $AT --source-dir $SRC --analyzer $AB --args "@@" --jobs 6 \
    --tsv $OUT/mujs_${tag}.tsv >> $OUT/mujs.log 2>&1
  echo "--- done $r exit=$? $(date)" >> $OUT/mujs.log
done
echo "ALL DONE $(date)" >> $OUT/mujs.log
