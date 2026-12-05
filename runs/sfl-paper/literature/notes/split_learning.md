# Split learning and split federated learning

**Needs of the paper:** define SL, SplitFed V1 and V2 and the cut layer; identify what is known about heterogeneity in SFL.

## Split learning: model split between client and server
[vepakomma2018split] proposes SplitNN configurations in which health entities train a deep network without sharing raw data or model details; the network is cut so that the client holds the early layers and a server the rest. [gupta2018distributed] gives an independent early formulation of training a network across multiple agents (the registry holds no abstract for it, so it is cited only as a related origin). Vanilla SL, as implemented in `sl_cifar10.py`, processes clients one after another. Both works stop short of a controlled comparison with FL under label skew; ours trains all four algorithms on one ResNet18 cut, one budget, and several partitions.

## Federated averaging baseline
[mcmahan2016communication] introduces learning a shared model by averaging local updates. This is the FL baseline and the averaging rule used for the client-side (and, in V1, server-side) models. We use it as a baseline only.

## SplitFed: combining the two
[thapa2022splitfed] presents SplitFed learning to remove the slowness of relay-based SL. Its abstract reports accuracy similar to SL with less computation time per global epoch, and a communication advantage over FL that grows with client count. The paper also evaluates differential privacy and PixelDP. The two variants simulated here follow this design: V1 keeps one server-side model per client and averages both sides; V2 uses one shared server-side model updated sequentially and averages only client sides. (The abstract does not itself detail V1 versus V2; the project scripts define them.) That paper does not isolate how data heterogeneity changes the ranking of FL, SL, V1 and V2; we do, with repeated seeds and a Dirichlet sweep.

## Cut-layer and aggregation design
[shiranthika2023splitfed] shows that SFL robustness to packet loss depends on where the model is split and which aggregation strategy is used, supporting the view that the cut and aggregation are design choices. We hold the cut fixed and vary the data, so we do not address the cut-layer question.

## Heterogeneity in SFL
[tirana2026data] is the closest analysis. It reports catastrophic forgetting in SFL under heterogeneous data: client-side parts drift, and the sequentially trained server part is sensitive to processing order, with better accuracy on classes seen late in the sequence. It proposes Hydra as a mitigation. This bears directly on SFL-V2, whose shared server model is updated in sequence. [wang2026cyclesl] likewise notes that parallel SL and SFL often show reduced performance and convergence from client drift and lag, and proposes an aggregation-free cyclical scheme. [chen2025heterosfl] addresses label-skew non-IID data together with differing communication rates, reporting 16x to 256x training-time reduction with 1.24% to 5.59% accuracy loss for VGG11 on CIFAR10. These works propose remedies. We propose none: we measure unmodified FL, SL, SFL-V1 and SFL-V2 under IID, the repository's non-IID split and Dirichlet partitions (alpha 0.1, 0.5, 1.0), report mean and standard deviation over seeds, and test sensitivity to local epochs.

## Gap
Papers in the registry introduce methods or mitigations; we found none that offers a small, reproducible four-way comparison on the public code base with correctness tests. Our contribution is that comparison, at a reduced budget, on one dataset and model.
