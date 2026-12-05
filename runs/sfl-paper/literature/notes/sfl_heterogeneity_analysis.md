# Split federated learning under heterogeneous data

## Questions for the paper
1. What is known, in theory and experiment, about SFL-V1 versus SFL-V2 under non-IID data?
2. How is heterogeneity usually simulated and benchmarked?
3. What does this project add?

## Origin of SFL
[thapa2022splitfed] introduces SplitFed learning, merging FL and SL. Its abstract reports test accuracy similar to SL with lower computation time per global epoch for multiple clients, plus differential privacy and PixelDP variants. Its emphasis is efficiency and privacy, not a controlled comparison under label skew. The project implements the two server-side designs (per-client server models, or one shared sequentially updated model) and compares them with FL and SL under IID and non-IID data.

## Convergence theory under heterogeneity
[han2024convergence] gives the first convergence analysis of SFL on heterogeneous data, with O(1/T) rates for strongly convex and O(1/T^(1/3)) for general convex objectives. It extends to non-convex objectives and unavailable clients, and reports that SFL outperforms FL and SL when data are highly heterogeneous across many clients. The result is a claim we can probe, but the experiments are not a repeated-seed comparison of V1 and V2 at 10 clients. We run such a comparison and report mean and standard deviation over seeds.

[ao2026federated] derives a convergence bound for gradient-compensated federated split learning that includes data heterogeneity and split layer. It proposes a new scheme and resource optimisation. We evaluate only unmodified baselines.

## Sequential training as the mechanism
[li2023convergence] (sequential FL) and [li2023convergenceb] (sequential split learning) prove guarantees on heterogeneous data. Both abstracts say sequential training is better than parallel FedAvg and report empirical support on extremely heterogeneous data. SFL-V2's shared server model is updated sequentially, so this suggests why V2 may behave differently from V1. These works do not compare V1 and V2. We test whether the ordering appears at a reduced budget across IID, Dirichlet and repository partitions.

## Direct V1/V2 comparison
[dachille2024impact] is the closest work. It defines SFL-V1 and SFL-V2 as we do and analyses cut-layer choice. It finds V1 relatively invariant to the cut and V2 significantly affected, and that V2 with a suitable cut outperforms FedAvg on heterogeneous data (four datasets, two networks). We hold the cut fixed and vary heterogeneity (IID, Dirichlet alpha, repository split) and local epochs, so the studies are complementary.

## Benchmarking non-IID data
[hsu2019measuring] synthesises a continuous range of non-identicalness (the Dirichlet-style label partition) and shows FedAvg accuracy falls as distributions diverge on CIFAR-10. [li2022federated] gives a systematic set of partitioning strategies and finds no FL algorithm best in all cases. Both cover FL only. We adopt the partition-sweep approach for SL and the two SFL variants, and report per-client label distributions.

## Position
Prior SFL work either proves convergence, optimises resources or varies the cut layer. The project offers a controlled, reproducible measurement of FL, SL, SFL-V1 and SFL-V2 across IID, Dirichlet (0.1, 0.5, 1.0) and the repository's non-IID split, with repeated seeds, a local-epoch sensitivity test and correctness checks of the split code. Limitation: a reduced round budget, one dataset and one model, so results illustrate rather than confirm the asymptotic theory.
