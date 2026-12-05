R=experiments/runs/main_iid_seed1234
run(){ python $R/sfl_harness.py --algos $1 --split iid --seed 1234 --rounds 15 --local_epochs 1 --out $R/parts/$1 --data experiments/data > $R/log_$1.txt 2>&1; }
run fl & run sl & wait
run v1 & run v2 & wait
echo done > $R/done.txt
