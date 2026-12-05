# Paper report: Live Verification of Passports for GPUs and AI Agents: Removing Stale Trust in ComputeID

## What was produced

- `paper/main.tex` with 7 sections, about 4,172 words
- `paper/refs.bib`: 60 papers in the library, 47 cited
- PDF: no-latex (LaTeX is not installed; paper/main.tex was written and passed the lint checks)
- Package: `dist/computeid-sdk-paper.zip`

## What was checked

- Citations: all 47 cited keys resolve to papers returned by OpenAlex/arXiv or supplied in your .bib
- Numbers: 0 unmatched against 99 recorded evidence values; 0 derived value(s) accepted by the final checker
- Experiments: 5 completed with logs (ablation_local_flag_vs_live, mock_error_mapping, mock_request_cost_scaling, mock_revocation_semantics, static_sdk_inventory); 0 planned but not completed; 32 findings in the evidence file
- Independent review: recommendation `weak reject`, scores {"soundness": 3, "clarity": 4, "significance": 2, "originality": 2}
- Final check: passed

## Remaining concerns from the final check

- The evaluation covers client logic only against an author-written loopback mock; signatures, hashing, audit trail and Trust Score are unevaluated.
- The ablation baseline is a re-implementation from a changelog and illustrates a mechanism, not a rate.
- No comparison with TTL caching, batch endpoints or signed short-lived credentials was run.

## Claims the evidence does not support (left out or softened)

- No figure produced: matplotlib is not installed and the request-scaling result fits in table t1.
- All results come from a stdlib mock server on loopback; nothing tests the real hosted API, its cryptographic verification, real-network latency, or the immutable audit trail.
- The source contains no signing, hashing or Merkle code, so claims of an immutable audit trail, hybrid signing or post-quantum security are backend claims only. No post-quantum performance was measured.
- The ablation baseline is a re-implementation from the CHANGELOG, not the actual 1.x code; its 0.4 accuracy follows by construction and depends on the chosen scenario mix (60% of events changed server state).
- Contextual Trust Score, trust graph and revocation-impact preview were not run or evaluated.
- The SDK is not shown to be faster than anything: verify_agent beating bare requests.get reflects session connection reuse, not an SDK speedup.
- Test count conflict: the static inventory counts 16 tests, the brief fact f4 says 15; do not state a test count without resolving it.
- Algorithm naming is inconsistent (ML-DSA-65/87 in source and docs; Dilithium3/Kyber768 in the whitepaper); which one the backend uses is not supported.
- A 204 response on a verify-style call returns None and would make is_trusted() raise AttributeError; reasoned from code, not tested.
- The revocation log summary line reports 21 is_trusted cases and all_requests_match false, unlike result.json (30 cases, 16 matrix). The runner attributes this to one non-network case mislabelled as expecting 1 request. The 30/30 and 16/16 counts are used; the one-request finding applies to real is_trusted() calls only.

## Experiments that could not be run

- {"what": "Real-backend latency, revocation propagation time (whitepaper 60 s target), trust-score sensitivity to delegator status", "why": "The computeid-backend is closed and no API key or service is available"}
- {"what": "Validation of cryptographic strength, signature unforgeability, audit-trail immutability, hardware attestation", "why": "All cryptography is server-side and not in the repository; the SDK does not verify signatures"}
- {"what": "Running the 15 integration tests", "why": "They require the live backend and credentials"}
- {"what": "Comparison with SPIFFE/SPIRE, DIDs or TPM attestation", "why": "None are installed or integrated here; discuss in related work only"}

## Time and cost

- Time: 14 minutes of agent work (34 agent attempts)
- Cost: $4.14 reported by the provider (about $3.24 at list prices)
- Tokens: 3,563,244 input (2,970,195 of them cached) and 146,268 output
- Models: claude-code:claude-sonnet-5-5
- With a Claude subscription, Claude Code usage counts against your plan limits instead of being billed per token; the cost above is what Claude Code reported.
- Estimate before the run: 11 minutes to 71 minutes, $4.54 to $17.04

## Before you submit

- Read the whole paper. You are the author and are responsible for every claim.
- Re-run the key experiments yourself and compare with `experiments/runs/*/result.json`.
- Open several cited papers and confirm they say what the text says they say.
- Check the venue's policy on AI assistance and edit the disclosure paragraph to match.
- Replace the author line, add acknowledgements, and apply the venue's template if you have not.
