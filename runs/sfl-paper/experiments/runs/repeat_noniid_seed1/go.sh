R=experiments/runs/repeat_noniid_seed1
for pair in "fl sl" "v1 v2"; do
 for al in $pair; do python $R/sfl_harness.py --algos $al --split repo --seed 1 --rounds 15 --local_epochs 1 --out $R/parts/$al --data experiments/data > $R/log_$al.txt 2>&1 & done
 wait
done
echo done > $R/done.txt
