import sys, os, json, hashlib, time, random
import numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import tissue.main
out = sys.argv[1]; D = sys.argv[2]; tag = sys.argv[3]
def run():
    np.random.seed(0); random.seed(0)
    adata, rna = tissue.main.load_paired_datasets(f"{D}/Spatial_count.txt", f"{D}/Locations.txt", f"{D}/scRNA_count.txt")
    adata.var_names=[x.lower() for x in adata.var_names]; rna.var_names=[x.lower() for x in rna.var_names]
    tissue.main.preprocess_data(rna, standardize=False, normalize=True)
    g=np.intersect1d(adata.var_names, rna.var_names); adata=adata[:,g].copy()
    tg="plp1"; texp=np.asarray(adata[:,tg].X.copy()).copy()
    adata=adata[:,[x for x in g if x!=tg]].copy()
    shapes=[adata.shape, rna.shape]
    tissue.main.predict_gene_expression(adata, rna, [tg], method="spage", n_folds=10, n_pv=10)
    tissue.main.build_spatial_graph(adata, method="fixed_radius", n_neighbors=15)
    tissue.main.conformalize_spatial_uncertainty(adata,"spage_predicted_expression",calib_genes=adata.var_names,grouping_method="kmeans_gene_cell",k=4,k2=2)
    tissue.main.conformalize_prediction_interval(adata,"spage_predicted_expression",calib_genes=adata.var_names,alpha_level=0.23)
    return adata, rna, texp, tg, shapes
t=time.time(); adata,rna,texp,tg,shapes=run(); rt=time.time()-t
m="spage_predicted_expression"
if tag=="run1":
    adata.write_h5ad(f"{out}/data/readme_upstream_result.h5ad")
    np.save(f"{out}/data/target_expn.npy", texp)
    pred=adata.obsm[m][tg].values; lo=adata.obsm[m+"_lo"][tg].values; hi=adata.obsm[m+"_hi"][tg].values
    err=np.abs(texp.flatten()-pred)
    cov=float(np.mean((texp.flatten()>=lo)&(texp.flatten()<=hi)))
    pd.DataFrame({m:pred,"lo":lo,"hi":hi,"actual":texp.flatten()}).to_csv(f"{out}/data/plp1_pred_intervals.csv")
    fig,(a,b)=plt.subplots(1,2,figsize=(10,4))
    xy=adata.obsm["spatial"]
    for ax,v,t_ in ((a,texp.flatten(),"Actual"),(b,pred,"Predicted")):
        v=np.log1p(np.clip(v,0,None)); v=np.minimum(v,np.percentile(v,95))
        im=ax.scatter(xy[:,0],xy[:,1],s=1,c=v); ax.axis("off"); ax.set_title(t_); fig.colorbar(im,ax=ax)
    fig.suptitle("SpaGE Prediction"); fig.savefig(f"{out}/images/spage_prediction.png",dpi=150); plt.close(fig)
    fig,(a,b)=plt.subplots(1,2,figsize=(10,4))
    for ax,v,t_ in ((a,err,"Imputation Error plp1"),(b,hi-lo,"PI width plp1")):
        v=np.log1p(np.clip(v,0,None)); v=np.minimum(v,np.percentile(v,95))
        im=ax.scatter(xy[:,0],xy[:,1],s=1,c=v); ax.axis("off"); ax.set_title(t_); fig.colorbar(im,ax=ax)
    fig.savefig(f"{out}/images/pi_vs_error.png",dpi=150); plt.close(fig)
    json.dump({"shapes":shapes,"runtime_s":rt,"coverage_plp1":cov,"pearson_plp1":float(np.corrcoef(pred,texp.flatten())[0,1]),
      "mean_pi_width":float(np.mean(hi-lo)),"obsm_keys":list(adata.obsm.keys())},open(f"{out}/data/summary.json","w"),indent=1)
else:
    ref=ad=__import__("anndata").read_h5ad(f"{out}/data/readme_upstream_result.h5ad")
    res={}
    for k in [m,m+"_lo",m+"_hi"]:
        a=adata.obsm[k].values; b=ref.obsm[k].values
        res[k]={"max_abs_diff":float(np.max(np.abs(a-b))),"allclose":bool(np.allclose(a,b,rtol=1e-6,atol=1e-8)),"cols_equal":list(adata.obsm[k].columns)==list(ref.obsm[k].columns)}
    res["obs_names_equal"]=list(adata.obs_names)==list(ref.obs_names)
    json.dump(res,open(f"{out}/data/replay_comparison.json","w"),indent=1)
