# Results summary

**Budget (all runs):** 15 rounds, 10 clients, 1 local epoch (2 in the sensitivity test), SGD lr 0.01, ResNet18 on CIFAR-10, one RTX 3080. Original repository: 200 rounds, 5 epochs. Seeds 1234, 1, 2 for the main comparison.

**Main comparison (table t2, figure fig1; mean ± sample std of final global test accuracy over 3 seeds).**
- IID: FL 76.18 ± 1.5, SL 86.34 ± 0.81, SFL-V1 77.49 ± 0.54, SFL-V2 76.51 ± 0.62. FL is far above 10% chance (sanity check passes). SL leads by about 9–10 points at this budget; V1, V2 and FL are within about 1.3 points of each other, comparable to the seed std.
- Repository non-IID: FL 19.64 ± 9.18, SL 11.15 ± 1.71, V1 17.64 ± 6.43, V2 12.88 ± 2.67. Everything is near chance with large round-to-round oscillation and large seed std; ranking is not established.
- Heterogeneity costs accuracy for every algorithm (IID minus non-IID findings recorded).

**Heterogeneity sweep (t3, fig2, single seed).** V1: 27.76 / 66.91 / 72.63 % at alpha 0.1 / 0.5 / 1.0 (IID 77.27). V2: 15.09 / 47.05 / 50.03 % (IID 76.28). Accuracy falls monotonically with skew; V1 is above V2 at every alpha at seed 1234 (differences recorded), though only one seed and one partition draw per alpha. The repository split (mean TV 0.7163) is about as skewed as alpha 0.1 (0.6927) (t5).

**Local epochs (t4, single seed).** 2 epochs vs 1 on the repo non-IID split: V1 16.53 vs 13.25, V2 21.0 vs 15.26 final; differences are within the noise seen across seeds.

**Correctness (t6).** 16 of 17 checks pass. Split equivalence is exact (max logit diff 0.0), partitions cover all 50000 indices exactly once, same-seed reruns are identical. One fail: FedAvg of identical models differs by 5.96e-08 (float rounding). Repo classes output 100 logits for CIFAR-10.

**Not supported:** see `not_supported` in evidence.json — no convergence claims, no comparison with full 200-round results, no reliable non-IID ranking, sweep and epoch tests are single-seed, wall-clock not comparable (shared GPU).
