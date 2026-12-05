import asyncio
import numpy as np, pandas as pd, pytest, anndata as ad
from conftest import call, sha, art, REF, PRED

T = "tissue_test_multiple_imputation"
BASE = dict(condition="condition", group1="A", group2="B", n_imputations=2, seed=0)
STATS = ["tstat", "pvalue", "varw", "varb", "poolmean"]


def test_reference_values(h5, outdir):
    h0 = sha(h5)
    r = call(T, dict(adata_path=h5, output_dir=outdir, **BASE))
    assert sha(h5) == h0
    assert r["num_genes"] == 32 and r["n_imputations"] == 2
    assert r["uns_keys"] == [f"spage_A_B_{k}" for k in STATS]
    df = pd.read_csv(art(r, ".csv"), index_col=0)
    assert df.shape == (32, 5)
    for k in STATS:
        ref = np.load(REF / f"mi_{k}.npy").ravel()
        np.testing.assert_allclose(df[k].values, ref, rtol=1e-6, atol=1e-12, equal_nan=True)
    out = ad.read_h5ad(art(r, ".h5ad"))
    np.testing.assert_allclose(np.asarray(out.uns["spage_A_B_tstat"], float).ravel(),
                               np.load(REF / "mi_tstat.npy").ravel(), rtol=1e-6)


@pytest.mark.parametrize("test", ["wilcoxon_greater", "wilcoxon_less"])
def test_changed_test_matches_direct_upstream(h5, outdir, test):
    from tissue.downstream import multiple_imputation_testing
    a = ad.read_h5ad(h5)
    np.random.seed(3)
    keys = multiple_imputation_testing(a, PRED, calib_genes=a.var_names, condition="condition", test=test,
                                       n_imputations=2, group1="A", group2="B", return_keys=True)
    r = call(T, dict(adata_path=h5, output_dir=outdir, **{**BASE, "seed": 3, "test": test}))
    df = pd.read_csv(art(r, ".csv"), index_col=0)
    pk = [k for k in keys if k.endswith("pvalue")][0]
    np.testing.assert_allclose(df["pvalue"].values, np.asarray(a.uns[pk], float).ravel(), rtol=1e-6)
    assert not np.allclose(df["pvalue"].values, np.load(REF / "mi_pvalue.npy").ravel())


def test_swapped_groups_and_symmetric_match_direct(h5, outdir):
    from tissue.downstream import multiple_imputation_testing
    a = ad.read_h5ad(h5)
    np.random.seed(0)
    keys = multiple_imputation_testing(a, PRED, calib_genes=a.var_names, condition="condition", group1="B",
                                       group2="A", n_imputations=2, symmetric=True, return_keys=True)
    r = call(T, dict(adata_path=h5, output_dir=outdir, **{**BASE, "group1": "B", "group2": "A", "symmetric": True}))
    assert r["uns_keys"] == list(keys)
    df = pd.read_csv(art(r, ".csv"), index_col=0)
    np.testing.assert_allclose(df["tstat"].values, np.asarray(a.uns[keys[0]], float).ravel(), rtol=1e-6)


def test_repeat_isolated(h5, outdir):
    r1 = call(T, dict(adata_path=h5, output_dir=outdir, **BASE))
    r2 = call(T, dict(adata_path=h5, output_dir=outdir, **BASE))
    assert not ({x["path"] for x in r1["artifacts"]} & {x["path"] for x in r2["artifacts"]})
    np.testing.assert_allclose(pd.read_csv(art(r1, ".csv")).tstat, pd.read_csv(art(r2, ".csv")).tstat)


def test_errors(h5, no_obsm, tmp_path):
    call(T, dict(adata_path=h5, **{**BASE, "condition": "nope"}), expect_error=True)
    r = call(T, dict(adata_path=h5, **{**BASE, "group1": "Z"}), expect_error=True)
    assert "not found" in r.content[0].text
    r = call(T, dict(adata_path=no_obsm, **BASE), expect_error=True)
    assert "missing" in r.content[0].text
    call(T, dict(adata_path=str(tmp_path / "x.h5ad"), **BASE), expect_error=True)
    call(T, dict(adata_path=h5, **{**BASE, "imp_method": "knn"}), expect_error=True)
    call(T, dict(adata_path=h5, **{**BASE, "test": "bogus"}), expect_error=True)


def test_schema():
    from fastmcp import Client
    from tissue_downstream import tissue_downstream_mcp

    async def go():
        async with Client(tissue_downstream_mcp) as c:
            return {t.name: t for t in await c.list_tools()}
    s = asyncio.run(go())[T].inputSchema
    assert set(s["required"]) == {"adata_path", "condition", "group1", "group2"}
    assert all("description" in p for p in s["properties"].values())
    assert set(s["properties"]["test"]["enum"]) == {"ttest", "wilcoxon_greater", "wilcoxon_less"}


def test_all_tools_param_descriptions():
    from fastmcp import Client
    from tissue_downstream import tissue_downstream_mcp

    async def go():
        async with Client(tissue_downstream_mcp) as c:
            return await c.list_tools()
    tools = asyncio.run(go())
    assert {t.name for t in tools} == {"tissue_test_multiple_imputation", "tissue_detect_uncertain_cells",
                                       "tissue_compute_filtered_pca", "tissue_compute_weighted_pca"}
    for t in tools:
        for k, v in t.inputSchema["properties"].items():
            assert "description" in v, (t.name, k)
