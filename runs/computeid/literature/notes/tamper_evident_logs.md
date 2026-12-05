# Tamper-evident audit logs

**What the paper needs.** ComputeID advertises an "immutable audit trail", but the client SDK (`project/computeid.py`) contains no logging, hashing or Merkle code, so the trail lives in the closed backend. This area supplies the vocabulary for what "immutable" must mean and what an outside party could verify.

## Foundations: untrusted loggers and auditable semantics
[crosby2009efficient] define tamper-evidence through an auditing process: an untrusted logger serves clients, and auditors challenge it to prove that logged events are still present and that the log is consistent. This is the reference point: "immutable" is only meaningful if clients or auditors can request such proofs. [wallach2010efficient] extend this to tamper-evident data structures for untrusted servers, observing that a server that knows a reply will not be checked is free to lie. [sandler2008finding] study how to find evidence in hash-chained logs after the fact. The SDK exposes no proof or consistency-check calls, so a client cannot currently perform this kind of auditing.

## Forward integrity and hardware or storage anchoring
[guardiolamuzquiz2022sealfsv2] describe forward integrity: after intrusion, an attacker cannot forge entries written before the compromise. [paccagnella2020custos] use trusted execution to make OS audit logs tamper-evident at system scale. [zhao2025rethinking] present Nitro, an eBPF-based audit logger with fine-grained tamper detection and lower overhead. These designs protect the log against a compromised host. ComputeID's threat model (compromised GPU server, or compromised backend operator) is not stated in the material reviewed.

## Logs for devices and IoT
[koisser2023accountability] target large-scale tamper-evident logging for smart devices, a setting close to DeviceID passports. [yagiz2026lightweight] propose a Merkle-tree pipeline for IoT edge log integrity that avoids blockchain consensus overhead. Both show device audit trails can be made verifiable without a ledger.

## Public transparency logs
Certificate Transparency (CT) makes mis-issued certificates publicly visible, but it relies on every client seeing the same log. [chuat2015efficient] and [meiklejohn2020think] study gossip and client audits to detect inconsistent views. The lesson for ComputeID: a single operator's log can show different histories to different verifiers unless tree heads are gossiped or audited. CT is also a close analogue for a registry that issues and revokes certificates.

## Audit logs for AI agents
Recent, mostly non-peer-reviewed work targets agent action logs directly. [li2026aegis] specify a portable evidence bundle with a signed certificate binding agent identity, chain head and event count for offline verification. [lorente2026audit] identify tool-using agents fabricating audit-trail evidence, which motivates logs written by the infrastructure rather than the agent.

## How the project differs
These systems publish a log design with verifiable proofs. ComputeID's audit trail is, as far as the project shows, a server-side feature. The paper should describe it as a backend property, state what a client can and cannot verify, and not present "immutable" as demonstrated. Compared with the logging-only work above, ComputeID's distinct element is binding agent actions to device and workload passports and permission certificates.
