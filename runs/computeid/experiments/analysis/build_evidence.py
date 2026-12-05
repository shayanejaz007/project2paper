import json
R = "experiments/runs/%s/result.json"
F = []
def f(i, s, v, u, src):
    F.append(dict(id=i, statement=s, value=v, unit=u, kind="measured", source=R % src))
rv = "mock_revocation_semantics"; er = "mock_error_mapping"; sc = "mock_request_cost_scaling"
ab = "ablation_local_flag_vs_live"; st = "static_sdk_inventory"
f("e1", "Cases where SDK behaviour matched expectation against the mock server (revocation, sequences, device and workload checks)", 30, "of 30 cases", rv)
f("e2", "Matrix cases ({sig,pq} x {active,revoked}) for is_trusted on AgentPassport and PassportOffice that matched", 16, "of 16 cases", rv)
f("e3", "HTTP requests per is_trusted() call (min and max both 1)", 1, "requests", rv)
f("e4", "Requests made by 10 repeated is_trusted() calls (no caching)", 10, "requests", rv)
f("e5", "Error-mapping cases behaving as expected (400, 401, 404, 500, 204, non-JSON 200, non-JSON 500, timeout, closed port)", 9, "of 9 cases", er)
f("e6", "Requests reaching the server from 5 keyed methods called without an api_key", 0, "requests", er)
f("e7", "Requests received from 3 public verify calls (agent, device, workload) that worked without a key", 3, "requests", er)
f("e8", "Elapsed time of the 1 s client timeout case", 1.01, "s", er)
f("e9", "Median wall time of get_active_agents() at N=200, 0 ms injected delay (200 requests per call)", 245.44, "ms", sc)
f("e10", "Median wall time of get_active_agents() at N=200, 5 ms injected delay (200 requests per call)", 1385.24, "ms", sc)
f("e11", "Per-request time at N=200, 0 ms delay", 1.227, "ms", sc)
f("e12", "Per-request time at N=200, 5 ms delay", 6.926, "ms", sc)
f("e13", "Median verify_agent latency at 0 ms delay", 1.226, "ms", sc)
f("e14", "Median requests.Session.get latency at 0 ms delay", 1.21, "ms", sc)
f("e15", "SDK overhead of verify_agent over Session.get at 0 ms delay", 0.016, "ms", sc)
f("e16", "SDK overhead of verify_agent over Session.get at 5 ms delay", -0.015, "ms", sc)
f("e17", "Median bare requests.get latency at 0 ms delay (new connection per call)", 3.501, "ms", sc)
f("e18", "Median bare requests.get latency at 5 ms delay (new connection per call)", 10.677, "ms", sc)
f("e19", "Median verify_agent latency at 5 ms delay", 6.946, "ms", sc)
f("e20", "1.x-style local-flag baseline correct on scenarios", 8, "of 20", ab)
f("e21", "Baseline false-trust decisions (trusted a revoked or invalid passport; all 12 untrusted cases)", 12, "decisions", ab)
f("e22", "Live 2.0.0 is_trusted() correct on scenarios (0 false-trust, 0 false-deny)", 20, "of 20", ab)
f("e23", "Server requests used by the 20 live checks", 20, "requests", ab)
f("e24", "Baseline accuracy", 0.4, "fraction", ab)
f("e25", "SDK module line count", 381, "lines", st)
f("e26", "Classes in SDK", 4, "classes", st)
f("e27", "Public methods (ComputeIDClient 17, AgentPassport 12, PassportOffice 5)", 34, "methods", st)
f("e28", "Distinct HTTP endpoints (7 GET, 6 POST, 4 DELETE)", 17, "endpoints", st)
f("e29", "Tests counted in the test file by the static inventory", 16, "tests", st)
f("e30", "Whitepaper matches for Dilithium3 (Kyber768 also 2); 0 matches for ML-DSA-65 or ML-DSA-87", 2, "matches", st)
f("e31", "SDK source matches for ML-DSA-87 (comments and docstrings only; no signing code)", 2, "matches", st)
f("e32", "Occurrences of the word immutable in the whitepaper (source: 0)", 9, "occurrences", st)
d = dict(findings=F, tables=[
 {"id": "t1", "caption": "Request cost of PassportOffice.get_active_agents() against a loopback mock (median of 5 repetitions)",
  "columns": ["N", "Requests/call", "Median ms (0 ms delay)", "Median ms (5 ms delay)"],
  "rows": [["1", "1", "1.3", "6.96"], ["10", "10", "12.86", "69.06"], ["50", "50", "67.2", "343.84"],
           ["100", "100", "125.66", "693.99"], ["200", "200", "245.44", "1385.24"]], "source": R % sc},
 {"id": "t2", "caption": "Ablation: 1.x-style local-flag check versus live 2.0.0 is_trusted() over 20 scenarios (8 unchanged, 6 revoked elsewhere, 3 RSA-flag, 3 PQ-flag failures)",
  "columns": ["Method", "Correct", "Accuracy", "False trust", "False deny", "Server requests"],
  "rows": [["Local-flag baseline", "8", "0.4", "12", "0", "0"], ["Live is_trusted()", "20", "1.0", "0", "0", "20"]], "source": R % ab}],
 figures=[],
 not_supported=[
 "No figure produced: matplotlib is not installed and the request-scaling result fits in table t1.",
 "All results come from a stdlib mock server on loopback; nothing tests the real hosted API, its cryptographic verification, real-network latency, or the immutable audit trail.",
 "The source contains no signing, hashing or Merkle code, so claims of an immutable audit trail, hybrid signing or post-quantum security are backend claims only. No post-quantum performance was measured.",
 "The ablation baseline is a re-implementation from the CHANGELOG, not the actual 1.x code; its 0.4 accuracy follows by construction and depends on the chosen scenario mix (60% of events changed server state).",
 "Contextual Trust Score, trust graph and revocation-impact preview were not run or evaluated.",
 "The SDK is not shown to be faster than anything: verify_agent beating bare requests.get reflects session connection reuse, not an SDK speedup.",
 "Test count conflict: the static inventory counts 16 tests, the brief fact f4 says 15; do not state a test count without resolving it.",
 "Algorithm naming is inconsistent (ML-DSA-65/87 in source and docs; Dilithium3/Kyber768 in the whitepaper); which one the backend uses is not supported.",
 "A 204 response on a verify-style call returns None and would make is_trusted() raise AttributeError; reasoned from code, not tested.",
 "The revocation log summary line reports 21 is_trusted cases and all_requests_match false, unlike result.json (30 cases, 16 matrix). The runner attributes this to one non-network case mislabelled as expecting 1 request. The 30/30 and 16/16 counts are used; the one-request finding applies to real is_trusted() calls only."])
json.dump(d, open("experiments/evidence.json", "w"), indent=1)
