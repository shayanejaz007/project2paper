R=experiments/runs/dirichlet_sweep_v2
for al in 0.1 0.5 1.0; do
python $R/sfl_harness.py --algos v2 --split dirichlet --alpha $al --seed 1234 --rounds 15 --local_epochs 1 --out $R/parts/dir$al --data experiments/data > $R/log_dir$al.txt 2>&1
done
echo done > $R/done.txt
