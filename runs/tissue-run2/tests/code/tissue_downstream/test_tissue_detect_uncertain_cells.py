import numpy as np, pandas as pd, pytest, anndata as ad
from conftest import call, sha, art, REF, PRED

T = "tissue_detect_uncertain_cells"


def _X(a):
    return a.obsm[PRED + "_hi"].values - a.obsm[PRED + "_lo"].values


def test_reference_stratified_otsu(h5, outdir):
    h0 = sha(h5)
    r = call(T, dict(adata_path=h5, stratification_column="condition", output_dir=outdir))
    assert sha(h5) == h0
    ref = np.load(REF / "detect_keep.npy")
    df = pd.read_csv(art(r, ".csv"))
    np.testing.assert_array_equal(df.loc[df.keep, "index"].values, np.sort(ref.astype(int)))
    assert r["n_cells"] == 3405 and r["n_kept"] == len(ref) == 2938 and r["n_dropped"] == 3405 - 2938
    a = ad.read_h5ad(h5)
    assert [str(c) for c in df.cell] == list(a.obs_names)
    out = ad.read_h5ad(art(r, ".h5ad"))
    assert list(out.obs_names) == list(a.obs_names[np.sort(ref.astype(int))])
    assert out.shape == (2938, 31)


@pytest.mark.parametrize("prop,strat", [("0.1", None), ("0.3", "condition"), ("otsu", None)])
def test_changed_inputs_match_direct(h5, outdir, prop, strat):
    from tissue.downstream import detect_uncertain_cells
    a = ad.read_h5ad(h5)
    exp = np.sort(np.asarray(detect_uncertain_cells(
        _X(a), proportion="otsu" if prop == "otsu" else float(prop),
        stratification=None if strat is None else a.obs[strat].values)))
    r = call(T, dict(adata_path=h5, proportion=prop, stratification_column=strat, output_dir=outdir))
    df = pd.read_csv(art(r, ".csv"))
    np.testing.assert_array_equal(df.loc[df.keep, "index"].values, exp)
    if prop != "otsu":
        assert abs(r["n_dropped"] - float(prop) * 3405) <= 5


def test_repeat_isolated(h5, outdir):
    r1 = call(T, dict(adata_path=h5, output_dir=outdir))
    r2 = call(T, dict(adata_path=h5, output_dir=outdir))
    assert not ({x["path"] for x in r1["artifacts"]} & {x["path"] for x in r2["artifacts"]})
    assert r1["n_kept"] == r2["n_kept"]


def test_errors(h5, no_obsm, tmp_path):
    call(T, dict(adata_path=h5, stratification_column="nope"), expect_error=True)
    call(T, dict(adata_path=no_obsm), expect_error=True)
    call(T, dict(adata_path=h5, imp_method="knn"), expect_error=True)
    call(T, dict(adata_path=h5, proportion="abc"), expect_error=True)
    call(T, dict(adata_path=str(tmp_path / "x.h5ad")), expect_error=True)
