import asyncio, anndata, numpy as np, pytest
from conftest import D, REF, OUT, inputs, call, sha


def run(args, err=False):
    return asyncio.run(call("tissue_predict_gene_expression", args, err))


@pytest.fixture(scope="module")
def pred():
    return run(dict(inputs(), target_genes=["plp1"], output_dir=str(OUT / "pred")))


def test_schema_and_return_format():
    from fastmcp import Client
    from tissue_upstream import tissue_upstream_mcp

    async def go():
        async with Client(tissue_upstream_mcp) as c:
            return {t.name: t for t in await c.list_tools()}
    t = asyncio.run(go())["tissue_predict_gene_expression"]
    props = t.inputSchema["properties"]
    assert set(t.inputSchema["required"]) == {"spatial_counts_path", "spatial_loc_path", "rnaseq_counts_path", "target_genes"}
    assert all(p.get("description") for p in props.values())
    assert set(props["method"]["enum"]) == {"spage", "knn", "tangram"}


def test_return_dict(pred):
    assert {"message", "reference", "artifacts"} <= set(pred)
    assert pred["n_cells"] == 3405 and pred["n_calibration_genes"] == 31
    assert pred["predicted_obsm_key"] == "spage_predicted_expression"


def test_matches_reference_prediction(pred):
    got = anndata.read_h5ad(pred["artifacts"][0]["path"])
    ref = anndata.read_h5ad(REF / "readme_upstream_result.h5ad")
    k = "spage_predicted_expression"
    assert got.shape == ref.shape == (3405, 31)
    assert list(got.obs_names) == list(ref.obs_names) and list(got.var_names) == list(ref.var_names)
    assert list(got.obsm[k].columns) == list(ref.obsm[k].columns)
    assert got.obsm[k].columns[0] == "plp1" and got.obsm[k].shape[1] == 32
    a, b = got.obsm[k].values, ref.obsm[k].values
    assert np.isfinite(a).all()
    np.testing.assert_allclose(a, b, rtol=1e-5, atol=1e-6)
    np.testing.assert_allclose(got.obsm["spatial"], ref.obsm["spatial"])


def test_target_correlation_matches_reference(pred):
    got = anndata.read_h5ad(pred["artifacts"][0]["path"])
    texp = np.load(REF / "target_expn.npy").flatten()
    r = np.corrcoef(got.obsm["spage_predicted_expression"]["plp1"].values, texp)[0, 1]
    assert r == pytest.approx(0.3096940521625915, abs=1e-4)


def test_changed_target_and_method_vs_direct_upstream():
    import tissue.main
    adata, rna = tissue.main.load_paired_datasets(str(D / "Spatial_count.txt"), str(D / "Locations.txt"), str(D / "scRNA_count.txt"))
    adata.var_names = [x.lower() for x in adata.var_names]
    rna.var_names = [x.lower() for x in rna.var_names]
    tissue.main.preprocess_data(rna, standardize=False, normalize=True)
    g = np.intersect1d(adata.var_names, rna.var_names)
    tg = [x for x in g if x != "plp1"][0]
    adata = adata[:, [x for x in g if x != tg]].copy()
    tissue.main.predict_gene_expression(adata, rna, [tg], method="knn", n_folds=5, n_neighbors=20)
    r = run(dict(inputs(), target_genes=[tg.upper()], method="knn", n_folds=5, knn_n_neighbors=20, output_dir=str(OUT / "knn")))
    got = anndata.read_h5ad(r["artifacts"][0]["path"])
    k = "knn_predicted_expression"
    assert list(got.obsm[k].columns) == list(adata.obsm[k].columns) and got.obsm[k].columns[0] == tg
    assert got.n_vars == adata.n_vars == 31
    np.testing.assert_allclose(got.obsm[k].values, adata.obsm[k].values, rtol=1e-5, atol=1e-6)
    assert "spage_predicted_expression" not in got.obsm


def test_n_pv_changes_result():
    r = run(dict(inputs(), target_genes=["plp1"], n_pv=5, n_folds=3, output_dir=str(OUT / "npv")))
    got = anndata.read_h5ad(r["artifacts"][0]["path"])
    ref = anndata.read_h5ad(REF / "readme_upstream_result.h5ad")
    assert not np.allclose(got.obsm["spage_predicted_expression"].values, ref.obsm["spage_predicted_expression"].values)


def test_inputs_unchanged_and_repeat_isolated():
    before = [sha(p) for p in inputs().values()]
    a = run(dict(inputs(), target_genes=["plp1"], n_folds=3, output_dir=str(OUT / "rep")))
    b = run(dict(inputs(), target_genes=["plp1"], n_folds=3, output_dir=str(OUT / "rep")))
    assert a["artifacts"][0]["path"] != b["artifacts"][0]["path"]
    assert [sha(p) for p in inputs().values()] == before


def test_errors():
    run(dict(inputs(), target_genes=["notagene"]), True)
    run(dict(inputs(), spatial_counts_path=str(D / "missing.txt"), target_genes=["plp1"]), True)
    run(dict(inputs(), target_genes=["plp1"], method="bogus"), True)
