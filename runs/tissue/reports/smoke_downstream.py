import sys, tempfile, os, anndata as ad
sys.path.insert(0, 'repo/TISSUE'); sys.path.insert(0, 'src/tools')
tmp = tempfile.mkdtemp()
a = ad.read_h5ad('notebooks/tissue_upstream_test/reference_adata.h5ad')
a.obs['condition'] = ['A' if i < a.n_obs // 2 else 'B' for i in range(a.n_obs)]
p = os.path.join(tmp, 'ref.h5ad'); a.write_h5ad(p)
import tissue_downstream as t
f = lambda x: x.fn if hasattr(x, 'fn') else x
r = f(t.tissue_test_differential_expression_multiple_imputation)(p, 'spage', 'condition', 'A', 'B', n_imputations=3, seed=0, output_dir=tmp)
print(r); print(open(r['artifacts'][0]['path']).read()[:300])
print(f(t.tissue_filter_uncertain_cells_pca)(p, 'spage', 'otsu', stratification_column='condition', output_dir=tmp))
print(f(t.tissue_compute_weighted_pca)(p, 'spage', n_components=5, output_dir=tmp))
