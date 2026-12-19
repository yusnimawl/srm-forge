#!/bin/bash
# Full accuracy: four study H designs at the full mesh, one at a time, each in its own scope; a failure is logged and the chain goes on.
R=/home/server/srm-forge; D=$R/runs/coupling/full-accuracy-2; C=$R/cache-bike-studies; PY=$R/.venv/bin/python
cd $R
echo "strokes before $(ls $C/strokes | wc -l) maps $(ls $C/*.h5 | wc -l) $(date '+%F %T')" > $D/times.txt
for n in seed3-33c2faff1cb9-s0 seed2-455f815f7702-s2 seed3-a2a6697625b4-s1 seed2-f9543fb7ac10-s1; do t=$(date +%s)
  systemd-run --user --scope -q -p MemoryHigh=20G -p MemoryMax=24G -p MemorySwapMax=4G \
    $PY $D/run_check.py $R $D/$n-full-calls.jsonl -- $D/$n-full.srm-setup.json --cache-dir $C --max-passes 12 --json $D/$n-full.json > $D/$n-full.log 2>&1
  echo "$n exit=$? seconds=$(( $(date +%s) - t )) strokes $(ls $C/strokes | wc -l) maps $(ls $C/*.h5 | wc -l) $(date '+%F %T')" >> $D/times.txt
done
echo end >> $D/times.txt
