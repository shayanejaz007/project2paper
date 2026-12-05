# Runtime validation
- Fresh env: tmp/clean-env (uv venv, CPython 3.11.17), created from TISSUE-env interpreter; installed `-r src/requirements.txt` (exit 0, 189 packages); `uv pip check` clean.
- tissue-sc installed (non-editable) from local checkout `./repo/TISSUE` (no git metadata; flit dynamic version). Imported from clean-env site-packages.
- verify_mcp_server.py with --require-all-tools: success, 13/13 cases, 5/5 tools, report reports/mcp-clean-environment.json. Logged tracebacks are from the expected error cases.
- Limits: requirements install from a relative local path (run from project root); stage 6 must bundle repo/TISSUE in the ZIP and re-test after extraction. Optional upstream deps (tangram, scvi, SpatialDE, harmonypy) not needed by the 5 tools and not validated.
- tmp/clean-env removed after the run; reports preserved.
