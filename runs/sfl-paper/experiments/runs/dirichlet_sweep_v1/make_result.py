"""Reads parts/dir<alpha>/raw.json (raw harness output) and the IID v1 curve from main_iid_seed1234; writes result.json, log.txt."""
import json
R = 'experiments/runs/dirichlet_sweep_v1'
metrics, curves, label_dist = {}, {}, {}
for al in ['0.1', '0.5', '1.0']:
    d = json.load(open(f'{R}/parts/dir{al}/raw.json'))
    c = d['algos']['v1']['curve']; k = 'dir' + al
    shard = [x['shard_mean_acc'] for x in c]; glob_ = [x['global_acc'] for x in c]
    metrics[f'{k}_v1_final_shard_mean_acc'] = shard[-1]
    metrics[f'{k}_v1_final_global_acc'] = glob_[-1]
    metrics[f'{k}_v1_best_shard_mean_acc'] = max(shard)
    metrics[f'{k}_v1_wallclock_s'] = d['algos']['v1']['seconds']
    curves[k] = {'shard_mean_acc': shard, 'global_acc': glob_}
    label_dist[k] = d['label_dist']
iid = json.load(open('experiments/runs/main_iid_seed1234/result.json'))
metrics['iid_v1_final_global_acc_from_main_iid'] = iid['metrics']['v1_final_global_acc']
curves['iid_from_main_iid_seed1234'] = iid['curves']['v1']
cmd = ("bash experiments/runs/dirichlet_sweep_v1/run_all.sh (runs for alpha in 0.1 0.5 1.0: "
       "python experiments/runs/dirichlet_sweep_v1/sfl_harness.py --algos v1 --split dirichlet --alpha <alpha> --seed 1234 "
       "--rounds 15 --local_epochs 1 --out experiments/runs/dirichlet_sweep_v1/parts/dir<alpha> --data experiments/data); "
       "python experiments/runs/dirichlet_sweep_v1/make_result.py")
res = {'id': 'dirichlet_sweep_v1', 'status': 'completed', 'command': cmd, 'metrics': metrics, 'curves': curves,
 'label_dist_per_client': label_dist, 'log': f'{R}/log.txt',
 'setup': 'NVIDIA RTX 3080 10GB (Windows 11), Python 3.13.5, torch 2.14.1+cu126 (cuda available True); seed 1234; 10 clients, 15 rounds, 1 local epoch, batch 128, SGD lr 0.01 mom 0.9 wd 5e-4, full participation, 10-class head; Dirichlet label partition (per class, proportions ~ Dir(alpha) over 10 clients, seeded 1234); test set in 10 random shards of 1000 (shard mean == global accuracy)',
 'deviations': 'Harness copied from experiments/runs/main_noniid_seed1234/sfl_harness.py (not experiments/code/). IID point taken from main_iid_seed1234 (not rerun). Accuracy is measured after aggregation with the updated global model (repository evaluates pre-aggregation). Earlier launches (under heavy GPU sharing with other experiments) stalled after round 1 and were killed without results (logs kept in old/); the sweep was relaunched on an idle GPU via run_all.sh (alpha 0.1 and 0.5 concurrently, then 1.0), same arguments and seed; per-run training budget is identical. Alpha 1.0 ran alone so its wall-clock is not comparable. Wall-clock values are affected by GPU sharing. Reduced budget: 15 rounds vs 200, 1 local epoch vs 5.',
 'notes': 'V1 final global test accuracy (%): ' + ', '.join(f"alpha {a}: {metrics['dir'+a+'_v1_final_global_acc']:.2f}" for a in ['0.1','0.5','1.0']) + f", IID {metrics['iid_v1_final_global_acc_from_main_iid']:.2f}. Single seed, not converged; see curves for the non-monotone early rounds."}
json.dump(res, open(f'{R}/result.json', 'w'), indent=1)
with open(f'{R}/log.txt', 'w') as out:
    for al in ['0.1', '0.5', '1.0']:
        out.write(f'===== log_dir{al}.txt =====\n')
        out.write(open(f'{R}/log_dir{al}.txt', errors='replace').read())
    out.write('===== metrics =====\n' + json.dumps(metrics, indent=1) + '\n')
print(json.dumps(metrics, indent=1))
