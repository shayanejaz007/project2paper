# Runtime validation (stage 5)
- Fresh venv: tmp/clean-env, Python 3.10.22 (same base as project env), created with `uv venv`.
- Install: `uv pip install -r src/requirements.txt` exit 0 (174 packages); `uv pip check` exit 0.
- Research package: tissue-sc installed non-editable from git+https://github.com/sunericd/TISSUE@2dd4bd2f5fbb7edcd827c7bea3db8b4108f2e3bf (matches local checkout HEAD); import resolves to tmp/clean-env site-packages.
- requirements.txt = dev snapshot (reports/environment-snapshot.txt) minus pytest/papermill/jupyter/notebook tooling; includes fastmcp 4.0.3, scanpy, squidpy, spatialde, wpca, harmonypy, etc.
- verify_mcp_server.py with --cases --require-all-tools using the clean interpreter: 19/19 cases passed, 6/6 tools (reports/mcp-clean-environment.json). Tracebacks in the log come from intentional negative cases.
- Not validated: optional upstream backends not in requirements (tangram, scvi, torch-based imputation paths) are outside the 6 tools' tested paths.
