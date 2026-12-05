import json, statistics as st, os
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
R='experiments/runs/'
def L(n): return json.load(open(R+n+'/result.json'))
F=[];T=[];NS=[]
def add(s,v,u,src,kind='measured'):
    F.append({"id":f"e{len(F)+1}","statement":s,"value":v,"unit":u,"kind":kind,"source":src}); return F[-1]['id']
A=['fl','sl','v1','v2'];N={'fl':'FedAvg (FL)','sl':'SL','v1':'SFL-V1','v2':'SFL-V2'}
runs={('noniid',1234):'main_noniid_seed1234',('noniid',1):'repeat_noniid_seed1',('noniid',2):'repeat_noniid_seed2',
('iid',1234):'main_iid_seed1234',('iid',1):'repeat_iid_seed1',('iid',2):'repeat_iid_seed2'}
fin={};cur={};best={}
for (sp,sd),n in runs.items():
    r=L(n)
    for a in A:
        fin[(sp,sd,a)]=r['metrics'][f'{a}_final_global_acc']
        best[(sp,sd,a)]=r['metrics'][f'{a}_best_shard_mean_acc']
        cur[(sp,sd,a)]=r['curves'][a]['global_acc']
        add(f"Final-round global test accuracy of {N[a]} on the {'repository non-IID' if sp=='noniid' else 'IID'} split, seed {sd} (15 rounds, 10 clients, 1 local epoch)",fin[(sp,sd,a)],'%',R+n+'/result.json')
        add(f"Best-round test accuracy of {N[a]} on the {sp} split, seed {sd}",best[(sp,sd,a)],'%',R+n+'/result.json')
# table per seed
rows=[]
for sp in ['noniid','iid']:
    for sd in [1234,1,2]:
        rows.append([sp,str(sd)]+[str(fin[(sp,sd,a)]) for a in A])
T.append({"id":"t1","caption":"Final-round global test accuracy (%) per split and seed; 15 rounds, 10 clients, 1 local epoch.","columns":["split","seed"]+[N[a] for a in A],"rows":rows,"source":"experiments/runs/*/result.json"})
# mean/std
ms={}
rows=[]
for sp in ['noniid','iid']:
    row=[sp]
    for a in A:
        v=[fin[(sp,s,a)] for s in [1234,1,2]]
        m=round(st.mean(v),2);sd_=round(st.stdev(v),2);ms[(sp,a)]=(m,sd_)
        src='experiments/runs/main_'+sp+'_seed1234/result.json'
        add(f"Mean over seeds 1234, 1, 2 of final global test accuracy, {N[a]}, {sp} split: mean of {v}",m,'%',src,'measured')
        add(f"Sample standard deviation (n-1) over seeds 1234, 1, 2 of final global accuracy, {N[a]}, {sp} split, inputs {v}",sd_,'%',src,'measured')
        row.append(f"{m} ± {sd_}")
    rows.append(row)
T.append({"id":"t2","caption":"Final global test accuracy (%), mean ± sample std over 3 seeds (1234, 1, 2).","columns":["split"]+[N[a] for a in A],"rows":rows,"source":"experiments/runs/*/result.json"})
for a in ['v1','v2','fl']:
    d=round(ms[('iid',a)][0]-ms[('noniid',a)][0],2)
    add(f"IID minus non-IID 3-seed mean final accuracy, {N[a]}: {ms[('iid',a)][0]} - {ms[('noniid',a)][0]}",d,'percentage points','experiments/runs/main_iid_seed1234/result.json')
d=round(ms[('iid','sl')][0]-ms[('iid','v1')][0],2)
add(f"IID 3-seed mean SL minus SFL-V1: {ms[('iid','sl')][0]} - {ms[('iid','v1')][0]}",d,'percentage points','experiments/runs/main_iid_seed1234/result.json')
d=round(ms[('iid','v1')][0]-ms[('iid','v2')][0],2)
add(f"IID 3-seed mean SFL-V1 minus SFL-V2: {ms[('iid','v1')][0]} - {ms[('iid','v2')][0]}",d,'percentage points','experiments/runs/main_iid_seed1234/result.json')
# curves figure: mean over seeds
fig,ax=plt.subplots(1,2,figsize=(10,3.6))
for i,sp in enumerate(['iid','noniid']):
    for a in A:
        cs=[cur[(sp,s,a)] for s in [1234,1,2]]
        m=[st.mean(x) for x in zip(*cs)];sd_=[st.stdev(x) for x in zip(*cs)]
        x=range(1,16);ax[i].plot(x,m,label=N[a]);ax[i].fill_between(x,[p-q for p,q in zip(m,sd_)],[p+q for p,q in zip(m,sd_)],alpha=.15)
    ax[i].set_title({'iid':'IID','noniid':'Repository non-IID'}[sp]);ax[i].set_xlabel('round');ax[i].set_ylabel('test accuracy (%)');ax[i].grid(alpha=.3)
ax[0].legend();plt.tight_layout();plt.savefig('paper/figures/curves_main.pdf');plt.close()
FG=[{"id":"fig1","path":"paper/figures/curves_main.pdf","caption":"Global test accuracy per round, mean and one standard deviation over seeds 1234, 1, 2, for the four algorithms on the IID and repository non-IID splits.","source":"experiments/runs/main_iid_seed1234/result.json"}]
# dirichlet
dv={}
for v in ['v1','v2']:
    r=L('dirichlet_sweep_'+v)
    for al in ['0.1','0.5','1.0']:
        dv[(v,al)]=r['metrics'][f'dir{al}_{v}_final_global_acc']
        add(f"Final global test accuracy of {N[v]} on Dirichlet alpha={al} partition, seed 1234",dv[(v,al)],'%',R+'dirichlet_sweep_'+v+'/result.json')
        add(f"Best-round accuracy of {N[v]} on Dirichlet alpha={al}",r['metrics'][f'dir{al}_{v}_best_shard_mean_acc'],'%',R+'dirichlet_sweep_'+v+'/result.json')
    dv[(v,'iid')]=fin[('iid',1234,v)]
rows=[[N[v]]+[str(dv[(v,k)]) for k in ['0.1','0.5','1.0','iid']] for v in ['v1','v2']]
T.append({"id":"t3","caption":"Heterogeneity sweep: final global test accuracy (%), seed 1234, 15 rounds, 1 local epoch. IID column from main IID run.","columns":["algorithm","alpha=0.1","alpha=0.5","alpha=1.0","IID"],"rows":rows,"source":"experiments/runs/dirichlet_sweep_v1/result.json"})
for k in ['0.1','0.5','1.0']:
    d=round(dv[('v1',k)]-dv[('v2',k)],2)
    add(f"SFL-V1 minus SFL-V2 final accuracy at Dirichlet alpha={k}: {dv[('v1',k)]} - {dv[('v2',k)]}",d,'percentage points','experiments/runs/dirichlet_sweep_v1/result.json')
fig,ax=plt.subplots(figsize=(4.5,3.4))
xs=['0.1','0.5','1.0','iid']
for v in ['v1','v2']: ax.plot(xs,[dv[(v,k)] for k in xs],'o-',label=N[v])
ax.axhline(10,ls=':',c='gray');ax.set_xlabel('Dirichlet alpha (iid = uniform)');ax.set_ylabel('final test accuracy (%)');ax.legend();ax.grid(alpha=.3)
plt.tight_layout();plt.savefig('paper/figures/dirichlet_sweep.pdf');plt.close()
FG.append({"id":"fig2","path":"paper/figures/dirichlet_sweep.pdf","caption":"Final test accuracy of SFL-V1 and SFL-V2 versus Dirichlet concentration, seed 1234; dotted line is 10% chance.","source":"experiments/runs/dirichlet_sweep_v1/result.json"})
# local epochs
r=L('local_epochs_sensitivity');m=r['metrics'];rows=[]
for v in ['v1','v2']:
    add(f"Final global accuracy {N[v]}, 2 local epochs, repo non-IID, seed 1234",m[f'{v}_e2_final_global_acc'],'%',R+'local_epochs_sensitivity/result.json')
    add(f"Final global accuracy {N[v]}, 1 local epoch, repo non-IID, seed 1234",m[f'{v}_e1_final_global_acc'],'%',R+'local_epochs_sensitivity/result.json')
    add(f"Difference 2 epochs minus 1 epoch final accuracy, {N[v]}",m[f'{v}_final_global_acc_diff_e2_minus_e1'],'percentage points',R+'local_epochs_sensitivity/result.json')
    add(f"Best-round accuracy {N[v]}, 2 local epochs",m[f'{v}_e2_best_shard_mean_acc'],'%',R+'local_epochs_sensitivity/result.json')
    add(f"Best-round accuracy {N[v]}, 1 local epoch",m[f'{v}_e1_best_shard_mean_acc'],'%',R+'local_epochs_sensitivity/result.json')
    rows.append([N[v],str(m[f'{v}_e1_final_global_acc']),str(m[f'{v}_e2_final_global_acc']),str(m[f'{v}_final_global_acc_diff_e2_minus_e1']),str(m[f'{v}_e1_best_shard_mean_acc']),str(m[f'{v}_e2_best_shard_mean_acc'])])
T.append({"id":"t4","caption":"Local-epoch sensitivity on the repository non-IID split, seed 1234 (accuracy %).","columns":["algorithm","final, 1 epoch","final, 2 epochs","difference","best, 1 epoch","best, 2 epochs"],"rows":rows,"source":"experiments/runs/local_epochs_sensitivity/result.json"})
# partition stats
pm=L('partition_label_distribution')['metrics'];rows=[]
for k,n in [('repo','repository'),('dir0.1','Dirichlet 0.1'),('dir0.5','Dirichlet 0.5'),('dir1.0','Dirichlet 1.0'),('iid','IID')]:
    rows.append([n,str(pm[f'{k}_min_client_size']),str(pm[f'{k}_max_client_size']),str(pm[f'{k}_mean_tv'] if k=='repo' else pm[f'{k}_mean_tv']),str(pm[f'{k}_mean_classes_ge_1pct']),str(pm[f'{k}_unique_indices'])])
    add(f"Mean total-variation distance of client label distribution to uniform, {n} partition",pm[f'{k}_mean_tv'],'TV','experiments/runs/partition_label_distribution/result.json')
    add(f"Client size range {n} partition: min {pm[f'{k}_min_client_size']}, max {pm[f'{k}_max_client_size']}; unique indices {pm[f'{k}_unique_indices']} of 50000",pm[f'{k}_max_client_size'],'samples (max)','experiments/runs/partition_label_distribution/result.json')
    add(f"Mean number of classes per client with at least 1% of its samples, {n} partition",pm[f'{k}_mean_classes_ge_1pct'],'classes','experiments/runs/partition_label_distribution/result.json')
T.append({"id":"t5","caption":"Partition statistics (10 clients, seed 1234).","columns":["partition","min client size","max client size","mean TV to uniform","mean classes with >=1% mass","unique indices (of 50000)"],"rows":rows,"source":"experiments/runs/partition_label_distribution/result.json"})
for k in ['repo','iid','dir0.1','dir0.5','dir1.0']:
    p=f"experiments/runs/partition_label_distribution/heatmap_{k}.png"
    import shutil; shutil.copy(p,f"paper/figures/heatmap_{k}.png")
    FG.append({"id":f"fig_hm_{k}","path":f"paper/figures/heatmap_{k}.png","caption":f"Per-client label distribution heatmap, {k} partition.","source":p})
# correctness
c=L('correctness_tests')['metrics'];cs='experiments/runs/correctness_tests/result.json'
add("Correctness checks passed out of total",c['tests_passed'],f"of {c['tests_total']}",cs)
add("Correctness checks total",c['tests_total'],'checks',cs)
add("Max abs logit difference, client+server vs full ResNet18, repository classes",c['split_equivalence_max_abs_logit_diff_repo'],'logit',cs)
add("Max abs logit difference, client+server vs full ResNet18, harness",c['split_equivalence_max_abs_logit_diff_harness'],'logit',cs)
add("FedAvg of identical models: max abs parameter difference (check FAILED the exact-equality test)",c['fedavg_identical_max_abs_diff'],'abs diff',cs)
add("FedAvg of two models, max abs difference vs manual mean",c['fedavg_mean_of_two_max_abs_diff'],'abs diff',cs)
for a in A:
    add(f"Determinism, {a}: max abs accuracy difference between two identical-seed runs (1 round)",c[f'determinism_{a}_max_abs_acc_diff'],'%',cs)
    add(f"Determinism, {a}: max abs weight difference between two identical-seed runs",c[f'determinism_{a}_max_abs_weight_diff'],'abs diff',cs)
rows=[[k[5:] if k.startswith('pass_') else k,'pass' if v else 'FAIL'] for k,v in c.items() if k.startswith('pass_')]
T.append({"id":"t6","caption":"Correctness test outcomes (17 checks).","columns":["check","result"],"rows":rows,"source":cs})
add("Repository client and server classes default to 100 output classes although CIFAR-10 has 10; harness uses 10 (shape test)",100,'classes',cs)
NS=["Reduced budget (15 rounds, 1 local epoch versus 200 rounds, 5 local epochs in the repository): absolute accuracies are not comparable to the full configuration; no published numbers exist in the repository, so no comparison with them is supported.",
"Non-IID final-round accuracies are near 10% chance with strong round-to-round oscillation; rankings among FL, SL, SFL-V1 and SFL-V2 on the repository non-IID split are not established (e.g. SFL-V1 is best at seed 1 but not at others).",
"Dirichlet sweep and local-epoch sensitivity are single-seed (1234); the effect of 2 versus 1 local epochs is not shown to be reliable. Each Dirichlet alpha is a single partition draw. No FL or SL runs in the sweep.",
"Under IID, SL is about 10 points above the others at 15 rounds; this is a non-converged budget and does not show SL is better at convergence. Wall-clock times are not comparable because the GPU was shared between runs.",
"Correctness test 6 (FedAvg of identical models bit-exact) FAILED with max diff 5.96e-08 (float rounding in averaging); this is a tolerance issue, not a logic error shown by the other check (mean of two models exact). Determinism checks used a 1-round run whose accuracy was 10.0%, so they show weight/accuracy reproducibility but not trained-model behaviour.",
"Single dataset (CIFAR-10) and single model (ResNet18); no mitigation methods or other cut layers tested; BatchNorm effects not isolated.",
"The repository file cifar0.1.txt is a list of 10 index lists, not a dictionary; its README names no source paper."]
json.dump({"findings":F,"tables":T,"figures":FG,"not_supported":NS},open('experiments/evidence.json','w'),indent=1)
print(len(F)); [print(r) for r in T[1]['rows']]
