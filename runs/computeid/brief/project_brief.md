# Project brief: ComputeID SDK

## What it is
ComputeID is a cryptographic-identity service for AI compute. It issues "passports" to GPUs and servers (DevicePassport, the "DeviceID" of the notes), AI agents (AgentPassport, "AgentID") and bounded workloads (WorkloadPassport). Each passport has a capability list and a server-side action log. The repository `project/` is only the Python **client SDK** (`project/computeid.py`, 381 lines, one module, depends on `requests`). The server (computeid-backend, Node and Postgres) is not in the repository. The whitepaper (`project/ComputeID-Whitepaper.pdf`, v1.0, May 2026) describes the wider protocol vision.

## How it works
- `ComputeIDClient` (computeid.py) wraps one `_request` method. It sends an `X-API-Key` header and uses a default timeout of 15 s. It turns every HTTP status of 400 or above, and every network error, into a `ComputeIDError` that carries the status code and body. It raises locally if a call needs a key and none is set. The verify endpoints are public and need no key.
- Endpoints covered: register, verify and revoke for agents, devices and workloads; agent action logging; capability checks; a contextual per-action Trust Score (`POST /v1/trust-score`); a company trust summary; Trust Graph relationships (`delegates_to`, ownership); and a revocation-impact simulation.
- `AgentPassport` is a thin object wrapper. `is_trusted()` makes a fresh GET on every call and returns true only if both the classical and the post-quantum signature verify and the status is `active`. `PassportOffice` keeps only a set of passport IDs and re-verifies live, so it has no cache that could go stale.
- Cryptography is server-side. The docs say agent passports carry RSA-2048 plus ML-DSA-65 (FIPS 204) signatures and device passports use ML-DSA-87 (`INTEGRATION.md`, `computeid.py`). The whitepaper instead names CRYSTALS-Dilithium3 and Kyber768, which is a mismatch.
- Trust Score dimensions (README, CHANGELOG): identity, authority, integrity, evidence, relationship. The decision is ALLOW, CONDITIONAL_ALLOW or DENY. The relationship dimension borrows credit from a well-established owner or delegator.

## What is new, honestly
None of the ideas is new on its own. Signed identities, X.509-style certificates, capability-based authorization, hybrid classical and post-quantum signatures, and append-only logs all exist. The SDK is an engineering integration. The defensible contributions are:
1. A unified identity model covering hardware, agents and workloads under one passport and verification interface.
2. Live, per-call verification with no client trust state, combined with a contextual per-action trust decision instead of a static trust level.
3. A trust graph with a revocation-impact query, which previews the effect on trust of revoking a delegator before doing it.
4. A candid case study. The 1.x SDK was a purely local simulation whose `is_trusted()` checked only a local attribute. The 2.0.0 rewrite made every call real (`CHANGELOG.md`). This is a useful lesson for security-looking SDKs.

## Evidence that exists
- `project/tests/test_computeid.py` has 15 integration tests in one class. They cover register, verify, revoke-then-verify, capability grant and deny, action logging, the trust score including the relationship dimension, the alias endpoint, relationships and revocation impact, device and workload lifecycles, 404/400/401 error paths, a missing key raising before any network call, the wrapper, and PassportOffice. They need a running computeid-backend and the `COMPUTEID_TEST_API_KEY` environment variable. They cannot run here: `requests` is not installed and no backend is available. No recorded test output, benchmarks or logs exist.
- Whitepaper claims such as revocation propagating within 60 seconds, a 1-hour JWT expiry and a multi-party-computation (MPC) Threshold CA are design goals. Nothing in the repository verifies them.
- `dist/` holds a 1.1.0 wheel, which is stale against the 2.0.0 source (setup.py and README say 2.0.0).

## What could be measured
- Client-side behaviour against a local mock HTTP server (stdlib `http.server`) using the real `requests` code path. This covers error mapping for 4xx, 5xx, timeouts and non-JSON bodies, the missing-key check, the number of HTTP calls per `is_trusted()` or `get_active_agents()` (N tracked agents cost N requests), and client latency overhead. A script has to be written for this, for example `tmp/bench_client.py`, and `requests` must be installed. It measures the SDK only and says nothing about the real server's security.
- Static counts: lines, methods per class, endpoints covered (grep of `computeid.py`).
- A demonstration that `is_trusted()` returns False after a mock server revokes a passport, and when only one of the two signature flags is valid.
- Against a real backend (not available): register and verify latency, revocation propagation time, and trust-score sensitivity to delegator status.

## Weak points a sceptic will attack
- The repository is a thin REST wrapper. All cryptography, the audit trail, the trust score and revocation live in a closed server that cannot be inspected. The "immutable audit trail", "unforgeable" and "quantum-safe" claims cannot be assessed from this code. The SDK performs no signature verification itself and trusts the server's `signature_valid` flags. The INTEGRATION.md claim of offline verifiability is not implemented in the SDK.
- No hardware attestation exists in the SDK. `register_device` takes a name, a category and an optional `device_attestation_type`, so nothing proves that the device is the one claimed. This undercuts the GPU-fraud motivation.
- The audit trail is stored server-side by the vendor, so it is only as immutable as that operator. The whitepaper's decentralised and MPC phases are future work.
- Algorithm names are inconsistent across the docs (ML-DSA-65, ML-DSA-87, Dilithium3).
- The Trust Score weights and formula are not documented in this repository. The README points to the backend's `docs/design-trust-graph.md`.
- Tests need live infrastructure and have no recorded results. The compliance claims (EU AI Act, SOC2, CNSA 2.0) are marketing assertions. The pricing tiers are commercial and irrelevant to the science.
- The design is single-vendor, centralised and API-key-authenticated. There is no comparison with SPIFFE/SPIRE, X.509, DIDs and verifiable credentials, TPM or remote attestation, or agent-authorization proposals.
