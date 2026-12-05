# Notes: LLM agents turning papers and repositories into tools

**Questions for the paper.** (1) What is the pipeline family we use and where does it come from? (2) What are the closest alternatives for converting a repository into agent-callable tools? (3) What is MCP, the interface used?

## Paper-to-agent conversion
[miao2026reimagining] (preprint: [miao2025paper2agent]) introduce Paper2Agent, an automated framework that converts a research paper into an AI agent, built on the Model Context Protocol, which can explain and reproduce the paper's analyses. The workflow in this project is adapted from it. The abstracts describe the framework and its goals; they do not settle whether a particular generated tool reproduces the original numbers exactly on a given method. **Our difference:** we claim no novelty. We run an adapted workflow on one existing method (TISSUE), report two failures of its integrity check (omitted `wpca`, a file edited outside ownership), and test the resulting tools by exact per-cell comparison with a direct run, plus a negative control.

## Repository-to-tool conversion
[wolflein2025llm] (ToolMaker) builds tools from scientific code repositories automatically, motivated by life-science work accompanied by public code. [di2026toolrosella] (ToolRosella) turns heterogeneous scientific repositories into standardized tools for agents. Both address the same step as our environment/tool-wrapping stages. **Our difference:** we do not compare against them; we study one repository, with enforced file ownership, a hash ledger and independent verifiers, and measure agreement of outputs, not tool-creation success rates.

## MCP as interface and domain wrappers
[hou2026model] and [singh2025survey] review MCP (client-server architecture, tool discovery, security threats). [widjaja2025bioinfomcp] provides MCP interfaces for bioinformatics tools. These support describing MCP as the standard tool interface and show that wrapping bioinformatics software is an active area. **Our difference:** we use MCP only as the access layer, and do not analyse protocol security.

## Autonomous research agents and reproduction
[schmidgall2025agent] (Agent Laboratory) takes a research idea through literature review, experiments and report writing; [yan2025lmr] evaluates agents on reproducing language-modeling research. These are broader or benchmark-oriented. **Our difference:** a narrow, task-bounded pipeline on a published method, validated by identical per-cell results rather than by benchmark scores.

## Gaps
No selected abstract reports exact numerical agreement between a generated tool and a direct run for a statistical method such as calibrated prediction intervals; our report provides a single-case check of this (one gene, one dataset, one method).
