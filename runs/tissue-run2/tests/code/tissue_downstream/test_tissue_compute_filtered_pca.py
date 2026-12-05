import numpy as np, pandas as pd, pytest, anndata as ad
from conftest import call, sha, art, REF, PRED

T = "tissue_compute_filtered_pca"


def test_reference(h5, outdir):
    h0 = sha(h5)
    r = call(T, dict(adata_path=h5, stratification_column="condition", output_dir=outdir))
    assert sha(h5) == h0
    kept = pd.read_csv(art(r, "kept_cells.csv"))
    np.testing.assert_array_equal(kept["index"].values, np.load(REF / "filtered_keep.npy"))
    assert r["n_kept"] == 2938 and r["pc_shape"] == [3405, 15] and r["obsm_key"] == PRED + "_PC15_"
    pcs = pd.read_csv(art(r, "filtered_pca.csv"), index_col=0)
    ref = np.load(REF / "obsm_spage_predicted_expression_PC15_.npy")
    assert pcs.shape == ref.shape and np.isfinite(pcs.values).all()
    np.testing.assert_allclose(pcs.values, ref, rtol=1e-5, atol=1e-6)
    out = ad.read_h5ad(art(r, ".h5ad"))
    np.testing.assert_allclose(out.obsm[PRED + "_PC15_"], ref, rtol=1e-5, atol=1e-6)
    assert [str(i) for i in pcs.index] == list(out.obs_names)


@pytest.mark.parametrize("kw", [dict(n_components=5, proportion="0.2"), dict(scale=False, normalize=True)])
def test_changed_inputs_match_direct(h5, outdir, kw):
    from tissue.downstream import filtered_PCA
    a = ad.read_h5ad(h5)
    n = kw.get("n_components", 15)
    keep = filtered_PCA(a, "spage", proportion=float(kw["proportion"]) if "proportion" in kw else "otsu",
                        n_components=n, scale=kw.get("scale", True), normalize=kw.get("normalize", False),
                        return_keep_idxs=True)
    r = call(T, dict(adata_path=h5, output_dir=outdir, **kw))
    assert r["pc_shape"] == [3405, n]
    np.testing.assert_array_equal(pd.read_csv(art(r, "kept_cells.csv"))["index"].values, np.asarray(keep))
    np.testing.assert_allclose(pd.read_csv(art(r, "filtered_pca.csv"), index_col=0).values,
                               a.obsm[PRED + f"_PC{n}_"], rtol=1e-5, atol=1e-6)


def test_repeat_isolated(h5, outdir):
    r1 = call(T, dict(adata_path=h5, output_dir=outdir))
    r2 = call(T, dict(adata_path=h5, output_dir=outdir))
    assert not ({x["path"] for x in r1["artifacts"]} & {x["path"] for x in r2["artifacts"]})


def test_errors(h5, no_obsm, tmp_path):
    call(T, dict(adata_path=h5, stratification_column="nope"), expect_error=True)
    call(T, dict(adata_path=no_obsm), expect_error=True)
    call(T, dict(adata_path=h5, imp_method="knn"), expect_error=True)
    call(T, dict(adata_path=h5, n_components=1000), expect_error=True)
    call(T, dict(adata_path=str(tmp_path / "x.h5ad")), expect_error=True)
