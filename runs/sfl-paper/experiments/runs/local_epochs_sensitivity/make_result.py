"""Builds result.json, log.txt from parts/<algo>/raw.json plus the 1-epoch main run."""
import json
R='experiments/runs/local_epochs_sensitivity'
base=json.load(open('experiments/runs/main_noniid_seed1234/result.json'))
metrics={};curves={};args=None
for al in ['v1','v2']:
    d=json.load(open(f'{R}/parts/{al}/raw.json')); args=d['args']
    c=d['algos'][al]['curve']
    sh=[x['shard_mean_acc'] for x in c]; gl=[x['global_acc'] for x in c]
    metrics[f'{al}_e2_final_shard_mean_acc']=sh[-1]
    metrics[f'{al}_e2_final_global_acc']=gl[-1]
    metrics[f'{al}_e2_best_shard_mean_acc']=max(sh)
    metrics[f'{al}_e2_best_round']=float(sh.index(max(sh))+1)
    metrics[f'{al}_e2_wallclock_s']=d['algos'][al]['seconds']
    e1=base['metrics'][f'{al}_final_global_acc']
    metrics[f'{al}_e1_final_global_acc']=e1
    metrics[f'{al}_final_global_acc_diff_e2_minus_e1']=gl[-1]-e1
    metrics[f'{al}_e1_best_shard_mean_acc']=base['metrics'][f'{al}_best_shard_mean_acc']
    curves[al+'_e2']={'shard_mean_acc':sh,'global_acc':gl}
    curves[al+'_e1']=base['curves'][al]
res={'id':'local_epochs_sensitivity','status':'completed',
'command':f"python {R}/sfl_harness.py --algos <algo> --split repo --seed 1234 --rounds 15 --local_epochs 2 --out {R}/parts/<algo> --data experiments/data (run for v1 and v2 concurrently); python {R}/make_result.py",
'metrics':metrics,'curves':curves,'harness_args':args,'log':f'{R}/log.txt',
'setup':'NVIDIA RTX 3080 10GB, Windows 11, torch 2.14.1+cu126 (cuda available), seed 1234, 10 clients, 15 rounds, 2 local epochs, batch 128, SGD lr 0.01 mom 0.9 wd 5e-4, repo non-IID split cifar0.1.txt; 1-epoch comparison taken from main_noniid_seed1234 (same harness).',
'deviations':'Harness copied from main_noniid_seed1234 (experiments/code/ absent). v1 and v2 ran as two concurrent processes. Single seed only; one-seed differences near chance accuracy are within noise. Same harness caveats as the main run (post-aggregation evaluation).',
'notes':''}
json.dump(res,open(f'{R}/result.json','w'),indent=1)
open(f'{R}/log.txt','w').write(open(f'{R}/log_v1.txt').read()+'\n'+open(f'{R}/log_v2.txt').read())
print(json.dumps(metrics,indent=1))
