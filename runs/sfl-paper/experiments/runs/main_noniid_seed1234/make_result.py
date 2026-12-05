"""Reads parts/<algo>/raw.json (raw harness output) and writes result.json, log.txt."""
import json, os, glob
R = 'experiments/runs/main_noniid_seed1234'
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
cmd = ("python experiments/runs/main_noniid_seed1234/sfl_harness.py --algos <algo> --split repo --seed 1234 "
       "--rounds 15 --local_epochs 1 --out experiments/runs/main_noniid_seed1234/parts/<algo> --data experiments/data "
       "(run once for each of fl, sl, v1, v2; fl+sl concurrently, then v1+v2 concurrently); "
       "python experiments/runs/main_noniid_seed1234/make_result.py")
res = {'id': 'main_noniid_seed1234', 'status': 'completed', 'command': cmd, 'metrics': metrics,
       'curves': curves, 'label_dist_per_client': label_dist, 'harness_args': args,
       'log': 'experiments/runs/main_noniid_seed1234/log.txt',
       'setup': 'NVIDIA RTX 3080 10GB (Windows 11), Python 3.13.5, torch 2.14.1+cu126 (cuda available True), '
                'torchvision 0.29.1+cu126; seed 1234 (python/numpy/torch); 10 clients, 15 rounds, 1 local epoch, '
                'batch 128, SGD lr 0.01 mom 0.9 wd 5e-4, full participation, 10-class head; '
                'repo non-IID split cifar0.1.txt (client sizes 8920,5929,1384,5749,3899,4493,2122,4612,7607,5285), '
                'test set split into 10 random IID shards of 1000',
       'deviations': ('(1) Algorithms ran as separate processes, two at a time on the GPU, to fit the 30 min limit; '
                      'wall-clock seconds therefore include GPU sharing and are not a clean speed comparison. '
                      '(2) Harness is under the run folder (experiments/code/ was not writable). '
                      '(3) Accuracy is measured after aggregation of each round with the updated global model, '
                      'whereas the repository evaluates each client shard with the pre-aggregation global client model; '
                      'V1 uses fresh optimizers per client and a persistent (not re-copied per batch) server copy. '
                      '(4) shard-mean accuracy equals global accuracy because the 10 test shards are equal-sized IID '
                      'partitions of the 10000 test images. (5) Reduced budget: 15 rounds vs 200, 1 local epoch vs 5. '
                      '(6) CUDA wheel torch 2.11+cu128 failed to load cudnn DLL on this machine; cu126 build used. '
                      '(7) Two earlier launch attempts were killed (sequential attempt too slow for the limit; '
                      '4-way parallel attempt stalled on GPU memory) and produced no results.'),
       'notes': ('Under the repository non-IID split with a 15-round, 1-local-epoch budget, all four algorithms are near chance '
                 'at the final round: FL 16.38, SL 10.00, SFL-V1 13.25, SFL-V2 15.26 percent (global test accuracy over 10000 images). '
                 'FL and SFL-V1 oscillate strongly between rounds (e.g. FL alternates roughly 10-30 percent), so the best-round '
                 'values (FL 30.84, V1 30.19, V2 15.39, SL 14.43) differ greatly from final-round values and the final-round ranking '
                 'is not reliable from a single seed. SL stays at about chance (10 percent) in most rounds. '
                 'Reduced budget; no convergence reached; a single seed here.')}
json.dump(res, open(f'{R}/result.json', 'w'), indent=1)
with open(f'{R}/log.txt', 'w') as out:
    for al in ['fl', 'sl', 'v1', 'v2']:
        out.write(f'===== log_{al}.txt =====\n')
        txt = open(f'{R}/log_{al}.txt', errors='replace').read().replace('\r', '\n')
        out.write('\n'.join(l for l in txt.split('\n') if l.strip() and '%' not in l[:6]) + '\n')
    out.write('===== metrics =====\n' + json.dumps(metrics, indent=1) + '\n')
print(json.dumps(metrics, indent=1))
