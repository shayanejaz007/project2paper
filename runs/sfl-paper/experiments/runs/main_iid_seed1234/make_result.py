"""Reads parts/<algo>/raw.json (raw harness output) and writes result.json, log.txt."""
import json
R = 'experiments/runs/main_iid_seed1234'
ALGOS = ['fl', 'sl', 'v1', 'v2']
metrics, curves = {}, {}
label_dist = args = None
for al in ALGOS:
    d = json.load(open(f'{R}/parts/{al}/raw.json'))
    c = d['algos'][al]['curve']; label_dist = d['label_dist']; args = d['args']
    shard = [x['shard_mean_acc'] for x in c]; glob_ = [x['global_acc'] for x in c]
    metrics[f'{al}_final_shard_mean_acc'] = shard[-1]
    metrics[f'{al}_final_global_acc'] = glob_[-1]
    metrics[f'{al}_best_shard_mean_acc'] = max(shard)
    metrics[f'{al}_best_round'] = float(shard.index(max(shard)) + 1)
    metrics[f'{al}_wallclock_s'] = d['algos'][al]['seconds']
    curves[al] = {'shard_mean_acc': shard, 'global_acc': glob_}
cmd = ("python experiments/runs/main_iid_seed1234/sfl_harness.py --algos <algo> --split iid --seed 1234 "
       "--rounds 15 --local_epochs 1 --out experiments/runs/main_iid_seed1234/parts/<algo> --data experiments/data "
       "(run once for each of fl, sl, v1, v2; fl+sl concurrently, then v1+v2 concurrently, via run_all.sh); "
       "python experiments/runs/main_iid_seed1234/make_result.py")
notes = ('Final global test accuracy (10000 images, percent): '
         + ', '.join(f"{a} {metrics[a + '_final_global_acc']:.2f}" for a in ALGOS)
         + '; best-round shard-mean accuracy: '
         + ', '.join(f"{a} {metrics[a + '_best_shard_mean_acc']:.2f}" for a in ALGOS)
         + '. Single seed, reduced budget (15 rounds, 1 local epoch); not converged.')
res = {'id': 'main_iid_seed1234', 'status': 'completed', 'command': cmd, 'metrics': metrics,
       'curves': curves, 'label_dist_per_client': label_dist, 'harness_args': args,
       'log': f'{R}/log.txt',
       'setup': 'NVIDIA RTX 3080 10GB (Windows 11), Python 3.13.5, torch 2.14.1+cu126 (cuda available True), '
                'torchvision 0.29.1+cu126; seed 1234; 10 clients, 15 rounds, 1 local epoch, '
                'batch 128, SGD lr 0.01 mom 0.9 wd 5e-4, full participation, 10-class head; '
                'IID split (random equal partition of training images into 10 clients); '
                'test set split into 10 random shards of 1000',
       'deviations': ('(1) Algorithms ran as separate processes, two at a time on the GPU (fl+sl, then v1+v2); wall-clock includes GPU sharing, not a clean speed comparison. '
                      '(2) Harness copied from experiments/runs/main_noniid_seed1234/sfl_harness.py into the run folder instead of experiments/code/. '
                      '(3) Accuracy is measured after aggregation each round with the updated global model, whereas the repository evaluates with the pre-aggregation global client model. '
                      '(4) Shard-mean accuracy equals global accuracy because the 10 test shards are equal-sized partitions of the 10000 test images. '
                      '(5) Reduced budget: 15 rounds vs 200, 1 local epoch vs 5. '
                      '(6) fl and sl ran first (run_all.sh). The first v1+v2 launch stalled (no round completed in over 30 min) because 4 training processes from concurrent experiments shared the GPU; it was killed without results and v1+v2 were relaunched (run_v.sh, same arguments and seed) once the GPU was free. Total elapsed time exceeded the 30 min limit because of this; per-algorithm training budgets are identical. Wall-clock seconds are inflated by GPU sharing with other experiments.'),
       'notes': notes}
json.dump(res, open(f'{R}/result.json', 'w'), indent=1)
with open(f'{R}/log.txt', 'w') as out:
    for al in ALGOS:
        out.write(f'===== log_{al}.txt =====\n')
        txt = open(f'{R}/log_{al}.txt', errors='replace').read().replace('\r', '\n')
        out.write('\n'.join(l for l in txt.split('\n') if l.strip() and '%' not in l[:6]) + '\n')
    out.write('===== metrics =====\n' + json.dumps(metrics, indent=1) + '\n')
print(json.dumps(metrics, indent=1))
