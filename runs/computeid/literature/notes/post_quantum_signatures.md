# Post-quantum signatures and hybrid certificates

## Why the topic matters for ComputeID
ComputeID issues passports (DeviceID for GPUs and servers, AgentID for AI agents) and permission certificates whose value depends on signatures that stay verifiable for the life of an audit trail. RSA and elliptic-curve signatures are threatened by quantum-capable adversaries, which motivates a lattice-based signature alongside RSA. This note covers the scheme, its standard, hybrid certificate designs, and performance evidence.

## The scheme and its standard
CRYSTALS-Dilithium [ducas2018crystals] is a lattice-based signature scheme submitted to NIST's post-quantum call. Its design avoids discrete Gaussian sampling and is easily implemented in constant time. The abstract reports a public key 2.5 times smaller than the most efficient earlier lattice-based schemes that did not use Gaussian sampling. NIST later specified it as ML-DSA in the Module-Lattice-Based Digital Signature Standard [avanzi2024module]. That standard describes algorithms to generate and verify digital signatures that provide authentication and non-repudiation. For ComputeID this gives a standardised primitive to cite. The paper's choice is a design decision, not a new algorithm.

## Cost of lattice signatures
Performance work shows where the price lies. \citet{sikeridis2020post} study post-quantum authentication in TLS 1.3. \citet{strenzke2026scaling} analyse memory and bandwidth scaling of standardised post-quantum signatures, including X.509 integrations. \citet{jimenez2026signature} study where ML-DSA and SLH-DSA sit in TLS 1.3 certificate hierarchies, and how this changes the cost per role. Implementation work such as a high-throughput GPU Dilithium implementation [shen2022high] shows signing can be accelerated on the same class of hardware that ComputeID identifies. These works measure handshakes or implementations. They do not cover signed identity passports or audit records.

## Hybrid and dual-signature certificates
Migration cannot happen at once. \citet{aydeger2026post} examine cryptographic combiners and hybrid certificate designs for PKI migration, assessing performance, compatibility and security. \citet{chen2025comparative} compare hybrid post-quantum X.509 certificate schemes after NIST finalised its standards in August 2024. \citet{giron2024automated} address automated issuance of post-quantum certificates as a new challenge. The common thread is that a classical signature and a post-quantum signature can coexist so that verifiers of either kind keep working. That is the rationale for ML-DSA plus RSA dual signing.

## How ComputeID differs
The listed work targets TLS handshakes, X.509 hierarchies and implementation speed. ComputeID applies dual signing to passports and permission certificates for devices and AI agents, and verifies them live against a server on each trust query. The client SDK studied here does not itself implement the signatures. The paper should therefore cite this literature for the rationale of the dual design and should not claim measured post-quantum performance.
