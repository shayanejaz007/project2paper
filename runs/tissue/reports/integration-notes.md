# Integration notes
- src/TISSUE_mcp.py mounts tissue_upstream (2 tools) and tissue_downstream (3 tools), no prefixes; 5 unique tools.
- First acceptance run failed `wpca-default`: `wpca==0.1` (required by upstream weighted_PCA, commented out in the repo requirements.txt) was missing from TISSUE-env. Installed it with uv; refreshed reports/environment-requirements.txt. No production code changed.
- Second run: success, 13/13 cases (5 tools positive, errors, repeat calls).
- Scientific correctness of artifacts relies on the verifiers' full-matrix comparisons against direct upstream calls (production hashes unchanged by integration).
- Runtime-requirements stage must include wpca==0.1.
