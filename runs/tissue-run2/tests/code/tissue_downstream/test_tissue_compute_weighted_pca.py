import numpy as np, pandas as pd, pytest, anndata as ad
from conftest import call, sha, art, REF, PRED

T = "tissue_compute_weighted_pca"


def test_reference(h5, outdir):
    h0 = sha(h5)
    r = call(T, dict(adata_path=h5, n_components=5, output_dir=outdir))
    assert sha(h5) == h0
    w = np.load(art(r, "weights.npy"))
    ref = np.load(REF / "wpca_weights.npy")
    assert w.shape == ref.shape == (3405, 32) and np.isfinite(w).all()
    np.testing.assert_allclose(w, ref, rtol=1e-9, atol=1e-12)
    pcs = pd.read_csv(art(r, "weighted_pca.csv"), index_col=0)
    refpc = np.load(REF / "obsm_spage_predicted_expression_PC5_.npy")
    assert pcs.shape == refpc.shape == (3405, 5) and r["pc_shape"] == [3405, 5]
    np.testing.assert_allclose(pcs.values, refpc, rtol=1e-5, atol=1e-6)
    out = ad.read_h5ad(art(r, ".h5ad"))
    np.testing.assert_allclose(out.obsm[PRED + "_PC5_"], refpc, rtol=1e-5, atol=1e-6)


@pytest.mark.parametrize("kw", [dict(weighting="uniform"),
                                dict(weighting="inverse_pi_width", pca_method="pca"),
                                dict(weighting="inverse_norm_pi_width", log_transform=True, scale=False)])
def test_changed_inputs_match_direct(h5, outdir, kw):
    from tissue.downstream import weighted_PCA
    a = ad.read_h5ad(h5)
    exp_w = weighted_PCA(a, "spage", n_components=4, return_weights=True, **kw)
    r = call(T, dict(adata_path=h5, n_components=4, output_dir=outdir, **kw))
    w = np.load(art(r, "weights.npy"))
    np.testing.assert_allclose(w, np.asarray(exp_w), rtol=1e-9)
    np.testing.assert_allclose(pd.read_csv(art(r, "weighted_pca.csv"), index_col=0).values,
                               a.obsm[PRED + "_PC4_"], rtol=1e-5, atol=1e-6)
    if kw["weighting"] == "uniform":
        assert np.allclose(w, 1)
    elif kw["weighting"] == "inverse_pi_width":
        assert not np.allclose(w, np.load(REF / "wpca_weights.npy"))


def test_repeat_isolated(h5, outdir):
    a = dict(adata_path=h5, n_components=3, output_dir=outdir)
    r1 = call(T, a)
    r2 = call(T, a)
    assert not ({x["path"] for x in r1["artifacts"]} & {x["path"] for x in r2["artifacts"]})


def test_errors(h5, no_obsm, tmp_path):
    call(T, dict(adata_path=no_obsm), expect_error=True)
    call(T, dict(adata_path=h5, imp_method="knn"), expect_error=True)
    call(T, dict(adata_path=h5, weighting="bogus"), expect_error=True)
    call(T, dict(adata_path=h5, pca_method="bogus"), expect_error=True)
    call(T, dict(adata_path=str(tmp_path / "x.h5ad")), expect_error=True)
