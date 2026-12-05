# ResNet and CIFAR-10 setup

**Needs.** The paper must cite the architecture and dataset, and justify the setup as a sensible benchmark for heterogeneity studies.

## Architecture
Residual learning [he2015deep] reformulates layers as residual functions of their inputs; the abstract reports networks that are easier to optimize and gain accuracy with depth. ResNet18 is the model in all four simulations (FL, SL, SFL-V1, SFL-V2). The project splits it into a client-side and a server-side part. We cite the architecture as is; we change nothing in it. A later paper on identity mappings (he2016identity) was found, but its record has no abstract, so it is not selected or described.

## Dataset
CIFAR-10 originates from the tiny-images report [krizhevsky2009learning]. Its long use as a benchmark raises the question of test-set reuse; [recht2018do] measure CIFAR-10 classifiers on a newly built test set to probe this. Our use is the standard train/test split, so absolute accuracies are comparable only within this study. Also, the repository contains no published numbers to compare with.

## Non-IID training with normalised networks
Label skew is a known difficulty for decentralized training [hsieh2020non], and [li2022federated] provide an experimental study of federated learning on non-IID data silos with several partition strategies. We use this line of work to motivate a label-skew split (the repository's file) and Dirichlet partitions. These studies concern federated learning, not split federated learning; the project compares FL, SL and both SFL variants under identical budgets.

ResNet18 contains batch normalization. [wang2023why] analyse why BN damages federated learning on non-IID data, while [zhong2023making] find BN outperforms group normalization in many FL settings with exceptions. Both are relevant when interpreting accuracy gaps, but the project does not vary normalization, so any BN effect is a possible explanation and not something we test.

## Differences
The project differs from the above in comparing four training schemes, including split learning variants, on one fixed model and dataset, with a reduced but equal budget, multiple seeds and a Dirichlet sweep.

Note: the literature search printed an arXiv connection warning; results came from the other sources.
