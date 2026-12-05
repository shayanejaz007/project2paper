# Dirichlet label partitions and federated benchmarks

**Questions this topic answers.** (1) Why simulate heterogeneity by a tunable label partition, and which precedent supports a Dirichlet(alpha) sweep on CIFAR-10? (2) What evaluation practice do non-IID FL benchmarks follow, so the SFL comparison is judged fairly? (3) How does the project differ?

## Synthesizing non-identical client data
[hsu2019measuring] is the closest precedent. They synthesize CIFAR-10 client datasets with a continuous range of identicalness and measure FedAvg across it, showing performance degrades as distributions differ more. They report server momentum raising accuracy from 30.1% to 76.9% in the most skewed settings. The abstract does not name the Dirichlet distribution, so the Dirichlet link must be made through the tool paper below and through [li2022federated]'s partitioning strategies, not by attributing the exact protocol to Hsu et al. Their study covers FedAvg only. The project sweeps alpha (0.1, 0.5, 1.0, plus IID) and compares four algorithms, including two split-federated variants, without proposing a mitigation.

[jimenezgutierrez2024fedartml] gives Dirichlet-based partitioning methods and Jensen-Shannon and Hellinger distances to quantify non-IID-ness, with a controlled generation of label, feature and quantity skew. It supports using Dirichlet partitions as a controlled heterogeneity knob and reporting a heterogeneity measure per partition. The project reports per-client label counts for every partition instead of a distance, and works on CIFAR-10 rather than ECG data.

## Benchmark practice for non-IID FL
[li2022federated] argue earlier studies used rigid partitioning, propose comprehensive partitioning strategies, and evaluate state-of-the-art FL algorithms across them. They find non-IID data significantly lowers accuracy and no algorithm wins in all cases. This justifies testing several partition types and not drawing a single-setting conclusion. They benchmark FL algorithms; the project evaluates SL, SFL-V1 and SFL-V2 alongside FedAvg, adds repeated seeds, and reports mean and standard deviation.

[he2020fedml] motivates fair comparison: inconsistent datasets and models make algorithm comparison hard, so FedML offers single-machine simulation and reference baselines. The project follows the same spirit with one dataset, one ResNet18, one seed set and an identical reduced budget for all algorithms, but is a small comparison and not a library.

## Label skew and where it hurts
[zhang2022federated] treat label distribution skew explicitly and argue softmax cross-entropy is unsuitable under it, proposing logits calibration. [luo2021no] find the classifier layer is more biased than other layers under non-IID data and propose calibration, evaluated on CIFAR-10, CIFAR-100 and CINIC-10. Both propose remedies. The project proposes none; it measures how heterogeneity affects architectures that split the network between client and server, which these papers do not address. [luo2021no] gives a reason to expect the position of the split, relative to the classifier, to matter, but this remains a hypothesis for the experiments.

## Evaluation target
[chen2022bridging] stress that generic (global) and personalized performance are separate goals under divergent client distributions. The project reports global test accuracy only.

## Gaps
None of the retrieved abstracts compares split learning and split federated learning under Dirichlet partitions. The Dirichlet(alpha) protocol itself is not attributed in the retrieved abstracts to a specific paper, so the paper should describe it as a common practice supported by [hsu2019measuring], [li2022federated] and [jimenezgutierrez2024fedartml] without stating who introduced it.
