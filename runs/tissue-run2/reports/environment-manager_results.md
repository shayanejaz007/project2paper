# Environment manager results
- Interpreter: TISSUE-env/Scripts/python.exe, Python 3.10.22 (squidpy==1.2.3 pin needs <=3.10).
- Source: tissue-sc editable from repo/TISSUE @ 2dd4bd2f; tissue.__file__ resolves to repo/TISSUE/tissue/__init__.py.
- Installed: squidpy==1.2.3, fastmcp==4.0.3, pytest, pytest-asyncio, papermill, nbclient, ipykernel, jupytext, wpca==0.1, harmonypy==0.0.6, spatialde==1.1.3, setuptools<81 (80.10.2; old numba 0.55.2 needs pkg_resources).
- Kernel: `tissue-run2` ("Python (tissue-run2)") at TISSUE-env/share/jupyter/kernels/tissue-run2.
- Checks: `uv pip check` OK (exit 0); repo `test.py` run from repo/TISSUE prints "TISSUE tests passed!" (exit 0). Import check of function-level imports (SpatialDE, harmonypy, wpca PCA/WPCA/EMPCA + wpca.utils/wpca.wpca, skimage threshold_otsu, scipy/sklearn ones) passed; WPCA fit_transform ran. harmonypy knn_impute / SpatialDE test paths were imported only, not run end to end.
- Device: CPU only, no GPU needed.
- Deliberately left out: tangram-sc==1.0.3 and scvi-tools==0.19.0 (gimVI) - README tutorials use method="spage" only; these need torch and pins that conflict with Python 3.10 / this stack. `tissue.main` imports torch/tangram/scvi only inside those prediction functions, so Tangram/gimVI methods will fail. harmonypy 2.x needs a CMake build, so the pinned 0.0.6 is used.
- Warnings: sklearn 1.7 FutureWarning for wpca (handled by shim in repo). pytest.ini written at project root.
- Unresolved blockers: none.
