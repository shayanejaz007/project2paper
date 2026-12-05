# Evidence summary

All experiments drove the real SDK (project/computeid.py, v2.0.0) against a stdlib mock HTTP server on loopback. They show client logic only, not the hosted service.

- **Live verification.** is_trusted() matched the expected value in 30 of 30 cases, including all 16 {sig,pq} x {active,revoked} matrix cases for AgentPassport and PassportOffice. It returned True only when both signature flags were true and the status was active. Each call made exactly one GET; 10 repeated calls made 10 requests, so nothing is cached, and one passport object followed out-of-band revoke, restore and flag flips.
- **Errors.** 9 of 9 failure cases mapped as the code implies (JSON errors carry status and body; non-JSON 200, timeout at 1.01 s and closed port give ComputeIDError with no status; 204 returns None). Five keyed methods without an api_key raised locally with 0 requests sent. Three public verify calls worked without a key.
- **Cost.** get_active_agents() makes exactly N sequential requests (N = 1 to 200). Time is linear: 245.44 ms at N=200 with no delay, 1385.24 ms with 5 ms delay (about 1.2 and 6.9 ms per request). SDK overhead over Session.get is about 0.02 ms. Loopback only.
- **Ablation.** A 1.x-style local-flag check was correct on 8 of 20 scenarios (0.4), with 12 false-trust decisions; live 2.0.0 was correct on 20 of 20 using 20 requests. This holds by construction, and the baseline is a re-implementation with a scenario mix chosen by the runner.
- **Static inventory.** 381 lines, 4 classes, 34 public methods, 17 endpoints, only `requests` imported. No signing, hashing or Merkle code; algorithm names appear only in comments. Source and docs say ML-DSA-65/87, the whitepaper says Dilithium3/Kyber768. The whitepaper uses "immutable" 9 times, the source never.

**Not supported:** real-backend behaviour, the audit trail, post-quantum performance or security, Trust Score and trust graph, real-network latency. Test count is 16 by inventory but 15 in the brief; unresolved. No figures (matplotlib absent); tables t1 and t2 in evidence.json carry the data.
