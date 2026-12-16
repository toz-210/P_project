#!/bin/bash
LOG=~/measure/asan.log
exec >"$LOG" 2>&1
echo "START $(date)"
cd /subjects/mujs && make sanitize && echo "mujs asan built: $(ls build/sanitize/mujs)"
if [ ! -d /subjects/calc-asan ]; then cp -r /subjects/calc-ori /subjects/calc-asan; fi
cd /subjects/calc-asan && make clobber >/dev/null 2>&1; CCC="gcc -O0 -g -fsanitize=address" make target=Linux BLD_TYPE=calc-static-only && echo "calc asan built: $(ls calc)"
cd ~/P_project && python3 ~/measure/asan_replay.py
echo "ALL DONE $(date)"
