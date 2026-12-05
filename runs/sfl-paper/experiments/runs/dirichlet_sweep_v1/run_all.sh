R=experiments/runs/dirichlet_sweep_v1
run(){ python $R/sfl_harness.py --algos v1 --split dirichlet --alpha $1 --seed 1234 --rounds 15 --local_epochs 1 --out $R/parts/dir$1 --data experiments/data > $R/log_dir$1.txt 2>&1; }
run 0.1 & run 0.5 & wait
run 1.0
echo done > $R/done.txt
