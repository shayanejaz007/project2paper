# Environment manager results (attempt 1)
- Interpreter: TISSUE-env/Scripts/python.exe, CPython 3.11.17 (uv venv --python 3.11; README says 3.8 but squidpy>=1.2.3 resolved to 1.8.2 which needs newer Python; fastmcp 4 needs >=3.10)
- Source: tissue-sc installed from local checkout repo/TISSUE (commit 2dd4bd2f) as a non-editable copy; import origin: TISSUE-env/Lib/site-packages/tissue/__init__.py. Reinstall after any source change.
- Key versions: squidpy 1.8.2, scanpy 1.11.5, anndata 0.12.19, fastmcp 4.0.3, plus pytest, pytest-asyncio, papermill, nbclient, ipykernel, jupytext.
- Commands (exit 0): uv venv; uv pip install ...; uv pip check (compatible, 219 packages); ipykernel install; import check of tissue/squidpy/fastmcp OK (SyntaxWarning from docrep only).
- Kernel: `tissue-env` ("Python (tissue-env)") in TISSUE-env/share/jupyter/kernels/tissue-env, argv points to the project python.exe. Run papermill with --kernel tissue-env from this env.
- Device: no GPU needed; torch not installed (not required by the core package). The repo's optional deps (wpca, tangram, harmonypy, scvi-tools, spatialde) are commented out in requirements.txt and not installed.
- Unresolved: not scientifically validated; repo tests/test.py not run. Optional deps may be needed by specific tutorials.
- pytest.ini created ([pytest], asyncio_mode=auto, testpaths=tests).
