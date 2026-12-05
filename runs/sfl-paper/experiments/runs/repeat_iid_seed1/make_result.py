"""Reads parts/<algo>/raw.json (raw harness output) and writes result.json, log.txt."""
import json, os, glob
R = 'experiments/runs/repeat_iid_seed1'
metrics, curves = {}, {}
label_dist = args = None
for al in ['fl', 'sl', 'v1', 'v2']:
    d = json.load(open(f'{R}/parts/{al}/raw.json'))
    c = d['algos'][al]['curve']; label_dist = d['label_dist']; args = d['args']
    shard = [x['shard_mean_acc'] for x in c]; glob_ = [x['global_acc'] for x in c]
    metrics[f'{al}_final_shard_mean_acc'] = shard[-1]
    metrics[f'{al}_final_global_acc'] = glob_[-1]
    metrics[f'{al}_best_shard_mean_acc'] = max(shard)
    metrics[f'{al}_best_round'] = float(shard.index(max(shard)) + 1)
    metrics[f'{al}_wallclock_s'] = d['algos'][al]['seconds']
    curves[al] = {'shard_mean_acc': shard, 'global_acc': glob_}
cmd = ("python experiments/runs/repeat_iid_seed1/sfl_harness.py --algos <algo> --split iid --seed 1 "
       "--rounds 15 --local_epochs 1 --out experiments/runs/repeat_iid_seed1/parts/<algo> --data experiments/data "
       "(run once for each of fl, sl, v1, v2; fl+sl concurrently, then v1+v2 concurrently); "
       "python experiments/runs/repeat_iid_seed1/make_result.py")
fin = {al: metrics[f'{al}_final_global_acc'] for al in ['fl','sl','v1','v2']}
rank = ' > '.join(sorted(fin, key=lambda k: -fin[k]))
NOTES = ('IID split, seed 1, 15 rounds, 1 local epoch. Final global test accuracy (10000 images, percent): ' +
         ', '.join(f'{k} {v}' for k, v in fin.items()) + '. Final-round ranking: ' + rank +
         '. Reduced budget (15 rounds vs 200); single seed here, aggregated over seeds by the analyst.')
res = {'id': 'repeat_iid_seed1', 'status': 'completed', 'command': cmd, 'metrics': metrics,
       'curves': curves, 'label_dist_per_client': label_dist, 'harness_args': args,
       'log': 'experiments/runs/repeat_iid_seed1/log.txt',
       'setup': 'NVIDIA RTX 3080 10GB (Windows 11), Python 3.13.5, torch 2.14.1+cu126 (cuda available True), '
                'torchvision 0.29.1+cu126; seed 1 (python/numpy/torch); 10 clients, 15 rounds, 1 local epoch, '
                'batch 128, SGD lr 0.01 mom 0.9 wd 5e-4, full participation, 10-class head; '
                'IID split (random equal partition across 10 clients), '
                'test set split into 10 random IID shards of 1000',
       'deviations': ('(1) Algorithms ran as separate processes, two at a time on the GPU, to fit the 30 min limit; '
                      'wall-clock seconds therefore include GPU sharing and are not a clean speed comparison. '
                      '(2) Harness copied from main_iid_seed1234 into this run folder (experiments/code/ not used). '
                      '(3) Accuracy is measured after aggregation of each round with the updated global model, '
                      'whereas the repository evaluates each client shard with the pre-aggregation global client model; '
                      'V1 uses fresh optimizers per client and a persistent (not re-copied per batch) server copy. '
                      '(4) shard-mean accuracy equals global accuracy because the 10 test shards are equal-sized IID '
                      'partitions of the 10000 test images. (5) Reduced budget: 15 rounds vs 200, 1 local epoch vs 5. '
                      '(6) CUDA wheel torch 2.11+cu128 failed to load cudnn DLL on this machine; cu126 build used. '
                      '(7) GPU shared with other runners.'),
       'notes': NOTES}
json.dump(res, open(f'{R}/result.json', 'w'), indent=1)
with open(f'{R}/log.txt', 'w') as out:
    for al in ['fl', 'sl', 'v1', 'v2']:
        out.write(f'===== log_{al}.txt =====\n')
        txt = open(f'{R}/log_{al}.txt', errors='replace').read().replace('\r', '\n')
        out.write('\n'.join(l for l in txt.split('\n') if l.strip() and '%' not in l[:6]) + '\n')
    out.write('===== metrics =====\n' + json.dumps(metrics, indent=1) + '\n')
print(json.dumps(metrics, indent=1))
