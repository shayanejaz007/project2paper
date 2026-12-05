# Topic: uncertainty quantification for predicted spatial gene expression (TISSUE)

Questions this topic must answer: (1) what is TISSUE and what does it claim; (2) which prediction methods does it wrap; (3) what statistical idea underlies "calibrated intervals" and what coverage guarantee does that idea give; (4) what is the agent-based reproduction framework.

## Prediction of unmeasured genes from scRNA-seq
Imaging-based spatial transcriptomics measures only tens to hundreds of genes, so several methods predict the rest from a matched scRNA-seq reference. SpaGE [abdelaal2020spage] ("Spatial Gene Enhancement using scRNA-seq") is the predictor used in this project. Tangram [biancalani2021deep] aligns single-cell and spatial data with deep learning, and gimVI [lopez2019joint] is a joint model of unpaired scRNA-seq and spatial data for imputing missing genes. More recent predictors include a diffusion transformer, SpaDiT [li2024spadit]. These methods return point predictions. Their abstracts, as retrieved, do not describe per-cell uncertainty. This project does not compare predictors: it holds out one gene and uses SpaGE only. Tangram and gimVI were not installed or validated.

## TISSUE: calibrated uncertainty for predicted expression
TISSUE [sun2024tissue] (Sun et al., Nature Methods 2024) is the method under study. Its title states that it is an uncertainty-calibrated approach for predicting single-cell spatial transcriptomics and that it improves downstream analyses. The database supplied no abstract for it, so details of the method (spatial graph, calibration by clustering, intervals of width 1-alpha) come from the repository and the project configuration, not from the literature record. This is a reproduction study: we credit TISSUE to its authors and claim no novelty. We ask whether its intervals reach the nominal level on the bundled test data (one held-out gene, plp1), and whether an agent-built pipeline reproduces a direct run cell for cell.

## Statistical background: conformal prediction and coverage
TISSUE's calibrated intervals belong to the family of conformal-style, calibration-set methods. This is our framing; the abstract of [sun2024tissue] is unavailable to confirm it. Conformal inference builds a prediction band around any regression estimator [lei2016distribution], and [angelopoulos2021gentle] gives an introduction to conformal prediction and distribution-free uncertainty quantification. The standard guarantee is marginal coverage, on average over test points. Conditional coverage cannot be guaranteed distribution-free [barber2019limits]. This is why we measure empirical coverage on a gene and on calibration genes, rather than assuming it.

## Concerns about downstream use of predicted expression
TIDEST [testa2026accurate] is a 2026 bioRxiv preprint. Its abstract says reconstructed expression is typically treated as if observed, which overlooks prediction error and latent spatial variation, and that it proposes a framework for statistically valid analysis. It motivates the need for uncertainty-aware use of predictions. We do not evaluate it.

## Agent-built reproduction
Paper2Agent [miao2026reimagining] is a framework that converts a research paper into an AI agent. The project's pipeline is adapted from this workflow. It wraps TISSUE as tools and checks them. We report the pipeline's failures and its validation, and make no claim about Paper2Agent itself beyond using its design.

## How the project differs
Existing work proposes predictors, calibration theory or downstream-validity frameworks. This project proposes none. It is a narrow empirical check, with one gene, one dataset and one method, of TISSUE's coverage at 77% nominal, together with an exact-agreement test of three computations of the same analysis (direct run, agent tutorial run, agent-built tools) and a negative control.
