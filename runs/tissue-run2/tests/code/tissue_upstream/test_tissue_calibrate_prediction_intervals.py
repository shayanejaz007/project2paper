import asyncio, anndata, numpy as np, pandas as pd, pytest
from conftest import D, REF, OUT, inputs, call, sha


def run(args, err=False):
    return asyncio.run(call("tissue_calibrate_prediction_intervals", args, err))


@pytest.fixture(scope="module")
def chain():
    p = asyncio.run(call("tissue_predict_gene_expression", dict(inputs(), target_genes=["plp1"], output_dir=str(OUT / "chain_pred"))))
    path = p["artifacts"][0]["path"]
    c = run(dict(adata_path=path, output_dir=str(OUT / "chain_cal")))
    return path, c


def test_schema():
    from fastmcp import Client
    from tissue_upstream import tissue_upstream_mcp

    async def go():
        async with Client(tissue_upstream_mcp) as c:
            return {t.name: t for t in await c.list_tools()}
    t = asyncio.run(go())["tissue_calibrate_prediction_intervals"]
    assert t.inputSchema["required"] == ["adata_path"]
    assert all(p.get("description") for p in t.inputSchema["properties"].values())
    assert "kmeans_gene_cell" in t.inputSchema["properties"]["grouping_method"]["enum"]


def test_matches_reference_intervals(chain):
    path, c = chain
    assert {"message", "reference", "artifacts"} <= set(c) and len(c["artifacts"]) == 2
    got = anndata.read_h5ad(c["artifacts"][0]["path"])
    ref = anndata.read_h5ad(REF / "readme_upstream_result.h5ad")
    assert set(got.obsm.keys()) == set(ref.obsm.keys())
    for k in ref.obsm.keys():
        a, b = got.obsm[k], ref.obsm[k]
        if hasattr(b, "values"):
            assert list(a.columns) == list(b.columns)
            a, b = a.values, b.values
        if np.asarray(b).dtype.kind in "fi":
            np.testing.assert_allclose(np.asarray(a, float), np.asarray(b, float), rtol=1e-4, atol=1e-5, equal_nan=True, err_msg=k)
    k = "spage_predicted_expression"
    lo, hi = got.obsm[k + "_lo"]["plp1"].values, got.obsm[k + "_hi"]["plp1"].values
    texp = np.load(REF / "target_expn.npy").flatten()
    assert np.mean((texp >= lo) & (texp <= hi)) == pytest.approx(0.8599118942731278, abs=1e-3)
    assert float(np.mean(hi - lo)) == pytest.approx(7.578434488134711, rel=1e-3)
    ref_w = (ref.obsm[k + "_hi"].values - ref.obsm[k + "_lo"].values).mean()
    assert c["mean_interval_width"] == pytest.approx(ref_w, rel=1e-3)


def test_csv_consistent(chain):
    _, c = chain
    df = pd.read_csv(c["artifacts"][1]["path"])
    assert list(df.columns) == ["gene", "mean_interval_width"] and df.gene[0] == "plp1" and len(df) == 32
    assert df.mean_interval_width.mean() == pytest.approx(c["mean_interval_width"])


def test_alpha_changes_width(chain):
    path, c = chain
    r = run(dict(adata_path=path, alpha_level=0.5, output_dir=str(OUT / "alpha")))
    assert r["mean_interval_width"] < c["mean_interval_width"]


def test_graph_method_vs_direct_upstream(chain):
    import tissue.main
    path, _ = chain
    r = run(dict(adata_path=path, graph_method="fixed", n_neighbors=10, output_dir=str(OUT / "knn")))
    a = anndata.read_h5ad(path)
    k = "spage_predicted_expression"
    tissue.main.build_spatial_graph(a, method="fixed", n_neighbors=10)
    tissue.main.conformalize_spatial_uncertainty(a, k, calib_genes=a.var_names, grouping_method="kmeans_gene_cell", k=4, k2=2)
    tissue.main.conformalize_prediction_interval(a, k, calib_genes=a.var_names, alpha_level=0.23)
    got = anndata.read_h5ad(r["artifacts"][0]["path"])
    np.testing.assert_allclose(got.obsm[k + "_hi"].values, a.obsm[k + "_hi"].values, rtol=1e-4, atol=1e-5)


def test_input_unchanged_and_repeat(chain):
    path, _ = chain
    h = sha(path)
    a = run(dict(adata_path=path, output_dir=str(OUT / "rep")))
    b = run(dict(adata_path=path, output_dir=str(OUT / "rep")))
    assert a["artifacts"][0]["path"] != b["artifacts"][0]["path"]
    assert sha(path) == h


def test_errors(chain):
    path, _ = chain
    run(dict(adata_path=str(OUT / "nope.h5ad")), True)
    run(dict(adata_path=path, predicted_key="nokey"), True)
    run(dict(adata_path=path, graph_method="bogus"), True)
