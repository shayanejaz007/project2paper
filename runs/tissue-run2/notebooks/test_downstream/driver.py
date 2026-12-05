import sys, os, json, hashlib, random
import numpy as np, pandas as pd
import warnings; warnings.filterwarnings("ignore")
import tissue.main, tissue.downstream
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
R = "repo/TISSUE/tests/data/"
random.seed(0); np.random.seed(0)
adata, rna = tissue.main.load_paired_datasets(R+"Spatial_count.txt", R+"Locations.txt", R+"scRNA_count.txt")
adata.var_names=[x.lower() for x in adata.var_names]; rna.var_names=[x.lower() for x in rna.var_names]
tissue.main.preprocess_data(rna, standardize=False, normalize=True)
g=np.intersect1d(adata.var_names, rna.var_names); adata=adata[:,g].copy()
t="plp1"; adata=adata[:,[x for x in g if x!=t]].copy()
tissue.main.predict_gene_expression(adata, rna, [t], method="spage", n_folds=3, n_pv=10)
tissue.main.build_spatial_graph(adata, method="fixed_radius", n_neighbors=15)
tissue.main.conformalize_spatial_uncertainty(adata,"spage_predicted_expression",calib_genes=adata.var_names,grouping_method="kmeans_gene_cell",k=4,k2=2)
tissue.main.conformalize_prediction_interval(adata,"spage_predicted_expression",calib_genes=adata.var_names,alpha_level=0.23,compute_wasserstein=True)
adata.obs['condition']=['A' if i<round(adata.shape[0]/2) else 'B' for i in range(adata.shape[0])]
np.random.seed(0)
mi=tissue.downstream.multiple_imputation_testing(adata,"spage_predicted_expression",calib_genes=adata.var_names,condition='condition',group1="A",group2="B",n_imputations=2,return_keys=True)
res={"mi_return":repr(mi)[:500]}
for k in adata.uns.keys(): res.setdefault("uns_keys",[]).append(k)
X=adata.obsm["spage_predicted_expression_hi"].values-adata.obsm["spage_predicted_expression_lo"].values
keep=tissue.downstream.detect_uncertain_cells(X,proportion="otsu",stratification=adata.obs['condition'].values)
fk=tissue.downstream.filtered_PCA(adata,"spage",proportion="otsu",stratification=adata.obs['condition'].values,return_keep_idxs=True)
np.save(out+"/detect_keep.npy",np.asarray(keep)); np.save(out+"/filtered_keep.npy",np.asarray(fk))
wp=None; werr=None
try:
    wp=tissue.downstream.weighted_PCA(adata,"spage",n_components=5,return_weights=True)
except Exception as e: werr=repr(e)
res["weighted_pca_error"]=werr
if wp is not None: np.save(out+"/wpca_weights.npy",np.asarray(wp))
for k in adata.obsm.keys():
    if "PC" in k: np.save(out+f"/obsm_{k}.npy",np.asarray(adata.obsm[k]))
np.save(out+"/predicted.npy",adata.obsm["spage_predicted_expression"].values)
np.save(out+"/lo.npy",adata.obsm["spage_predicted_expression_lo"].values)
np.save(out+"/hi.npy",adata.obsm["spage_predicted_expression_hi"].values)
adata.obs.to_csv(out+"/obs.csv")
for k,v in adata.uns.items():
    try:
        if isinstance(v,pd.DataFrame): v.to_csv(out+f"/uns_{k}.csv")
    except Exception: pass
if isinstance(mi,(dict,pd.DataFrame)) : pass
res["pc_keys"]=[k for k in adata.obsm.keys() if "PC" in k]
res["n_keep_detect"]=int(np.sum(keep)) if np.asarray(keep).dtype==bool else int(len(keep)); res["n_keep_filtered"]=int(len(fk)) if np.asarray(fk).dtype!=bool else int(np.sum(fk))
res["shape"]=list(adata.shape)
json.dump(res,open(out+"/summary.json","w"),indent=1,default=str)
adata.write_h5ad(out+"/adata_final.h5ad")
