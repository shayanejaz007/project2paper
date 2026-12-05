# Federated learning with FedAvg: notes

Questions for the paper: (1) what is FedAvg and its aggregation rule; (2) why does non-IID data hurt it; (3) how is non-IID FL usually evaluated.

## The FedAvg baseline
[mcmahan2016communication] introduce learning from decentralized data that stay on devices, with a model obtained by aggregating locally computed updates; the abstract describes the iterative model-averaging method (FedAvg) and evaluates it on several architectures and datasets. It is the origin of the baseline in fl_cifar10.py and of the weight averaging that SFL-V1 applies to both sides and SFL-V2 applies to client sides only. The abstract does not address split models, so the project's contribution is not covered there. Surveys [kairouz2021advances] and [li2020federated] define the FL setting (many clients, central server, decentralized data) and name statistical and systems heterogeneity as central open problems. They are the references for framing, not for results.

## Why heterogeneity hurts FedAvg
[karimireddy2020scaffold] give convergence rates for FedAvg and prove client drift on non-IID data, giving unstable, slow convergence; they propose SCAFFOLD control variates. [tian2018federated] propose FedProx, a generalization of FedAvg for statistical and systems heterogeneity. [reddi2021adaptive] note that FedAvg is hard to tune and converges unfavorably, and propose adaptive federated optimizers. [li2021model] report that earlier heterogeneity methods struggle on image datasets with deep models and propose MOON. These works modify the optimizer or the loss. They stop short of our question: how the architectural choice (full-model FL, split learning, per-client or shared server-side model) interacts with heterogeneity. We use plain averaging with no correction term and compare the four training schemes on the same budget.

## Empirical evaluation on non-IID data
[li2022federated] is an experimental study of FL algorithms on non-IID data silos. It is the closest methodological precedent for label-skewed partitions. It benchmarks FL algorithms; we add split learning and both SFL variants, report mean and standard deviation over seeds, a Dirichlet sweep (alpha 0.1, 0.5, 1.0 and IID), and code-level correctness tests.

## Position of the project
FedAvg is the reference point: a shared full model, local training, averaged weights. The project asks whether placing part of the network on the server (sequential shared server model in SFL-V2, averaged per-client server models in SFL-V1) changes the sensitivity to heterogeneity relative to this baseline. None of the abstracts above report such a comparison, so we make no claims about their results beyond what is stated here.
