# Reproducibility and agents reproducing research code

**Questions this topic answers.** (1) What has been done on agents reproducing or deploying research code, and how is it evaluated? (2) What is known about multi-agent workflow design and where does it fail? (3) Where does our case study sit?

## Turning papers into agents
[miao2026reimagining] introduce Paper2Agent, an automated framework that converts a paper and its code into an AI agent that can explain and reproduce the paper's analyses. Our pipeline is adapted from this workflow. The abstract describes the framework and its aims; it does not tell us how it behaves on any particular repository such as TISSUE. This report is a reproduction study of one existing method (TISSUE) using such a pipeline; it claims no novelty for TISSUE or for the pipeline. The difference is that we measure, rather than assume, whether the agent-built tools match a direct run, per cell, and we include a negative control (different CV seed) and report the first run's integrity-check failure (omitted wpca, a file edited outside its owner).

## Benchmarks of agents on research repositories
SUPER [bogin2024super] asks whether LLMs can set up and execute tasks from research repositories, framed as autonomously reproducing results. CSR-Bench [xiao2025csr] evaluates agents deploying computer science research repositories, and ML-Bench [tang2023ml] evaluates LLMs and agents on repository-level machine-learning code, motivated by the difficulty of repository-scale understanding. These show environment setup and execution to be recognised hard steps, which is where our first run failed (a dependency commented out in the requirements was omitted). They stop short for our needs in that they score task success across many repositories and do not check numerical identity of a scientific result against a reference computation. Our study is a single-repository case, judged by exact per-cell agreement.

## Reproducing research from papers
LMR-Bench [yan2025lmr] and SciReplicate-Bench [xiang2025scireplicate] evaluate agents implementing code from papers (language-modeling research and NLP algorithm descriptions, respectively). [luo2026what] addresses replication of AI research, noting that agents often struggle to generate executable code. These concern re-implementation from text, in the NLP/ML domain. Our task differs: the code is already released, and the agent wraps and runs it; the domain is spatial transcriptomics.

## Multi-agent workflow design
[li2024survey] surveys LLM-based multi-agent systems, covering workflow, infrastructure and challenges. It gives context for our coordinator, which passes tasks between agents in stages, assigns file ownership, records outputs in a hashed ledger and uses independent verifiers. We found no registered paper that evaluates file-ownership enforcement or hash-ledger integrity checks for agent pipelines, so we describe this design from our own run reports and do not attribute it to prior work. The integrity failure we report (an agent editing a file it did not own) motivates those mechanisms.

## Coverage gap
The search surfaced no paper on computational reproducibility of bioinformatics software specifically that bears on agents; general-purpose results (e.g., DESeq2, NumPy) are tool papers, not reproducibility studies, and were not selected. Related-work text should therefore position the study against agent-reproduction benchmarks and avoid claims about the bioinformatics reproducibility literature.
