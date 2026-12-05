import numpy as np, anndata as ad, json, hashlib, glob, os
d="notebooks/test_downstream/data/"
a=ad.read_h5ad(d+"run1/adata_final.h5ad"); b=ad.read_h5ad(d+"run2/adata_final.h5ad")
out={"compare":{}, "mi":{}}
for k in ["tstat","pvalue","varw","varb","poolmean"]:
    key=f"spage_A_B_{k}"; x=np.asarray(a.uns[key],float); y=np.asarray(b.uns[key],float)
    out["compare"][key]=dict(max_abs_diff=float(np.nanmax(abs(x-y))),allclose=bool(np.allclose(x,y,equal_nan=True,rtol=1e-6,atol=1e-9)))
    np.save(d+f"run1/mi_{k}.npy",x); out["mi"][key]=dict(shape=list(x.shape),first5=x.ravel()[:5].tolist())
for f in ["detect_keep","filtered_keep"]:
    x=np.load(d+f"run1/{f}.npy"); y=np.load(d+f"run2/{f}.npy"); out["compare"][f]=dict(equal=bool(np.array_equal(x,y)),n=int(len(x)))
for f in ["predicted","lo","hi","obsm_spage_predicted_expression_PC15_","obsm_spage_predicted_expression_PC5_","wpca_weights"]:
    x=np.load(d+f"run1/{f}.npy"); y=np.load(d+f"run2/{f}.npy")
    out["compare"][f]=dict(shape=list(x.shape),max_abs_diff=float(np.nanmax(abs(x-y))),allclose=bool(np.allclose(x,y,atol=1e-6,equal_nan=True)))
out["hashes"]={os.path.relpath(p):hashlib.sha256(open(p,"rb").read()).hexdigest() for p in glob.glob(d+"run1/*")+glob.glob("repo/TISSUE/tests/data/*")}
json.dump(out,open("notebooks/test_downstream/replay_comparison.json","w"),indent=1)
print(json.dumps(out["compare"],indent=1)); print(out["mi"])
