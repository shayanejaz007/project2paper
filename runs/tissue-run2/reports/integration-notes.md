# Integration notes
- src/TISSUE_mcp.py mounts tissue_upstream (2 tools) and tissue_downstream (4 tools) without prefixes; production modules unchanged.
- Cases merged from both verifier reports (19 cases). One fixture fix: calibrate-readme expected obsm_keys order corrected to the real order (same key set); no production change.
- verify_mcp_server.py over stdio with --require-all-tools: success, 19/19 cases (stderr tracebacks come from the intentional negative case).
- Scientific artifact comparisons were done by the independent verifiers' pytest suites (15 + 25 passed); not rerun here.
