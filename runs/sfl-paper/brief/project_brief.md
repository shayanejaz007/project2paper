# Project brief: split federated learning on heterogeneous data (CIFAR-10, ResNet18)

## 1. What it is
A small public code base (`project/`, origin `TIANGeng708/Convergence-Analysis-of-Split-Federated-Learning-on-Heterogeneous-Data`, one commit) with four single-process simulations of distributed training on CIFAR-10 with a ResNet18: FL/FedAvg (`fl_cifar10.py`), vanilla split learning SL (`sl_cifar10.py`), SFL-V1 (`v1_cifar10.py`) and SFL-V2 (`v2_cifar10.py`). The README is two lines, names no paper, and says the user must change the dataset and the client-index file by hand. `cifar0.1.txt` is an example non-IID client split. Audience: researchers comparing split and federated algorithms under label skew. The paper is an empirical comparison of the four algorithms under IID and non-IID data.

## 2. How it works
All scripts hard-code 10 clients, 200 rounds, full participation (`frac = 1`), 5 local epochs, batch 128, SGD lr 0.01, momentum 0.9, weight decay 5e-4, seed 1234 (`SEED`), CIFAR-10 with random-crop and flip augmentation. Each round, clients are visited in a random order and each is trained from a copy of the global model.
- **FL**: whole ResNet18 trained locally, weights averaged (`FedAvg`) with an unweighted mean.
- **SL**: client side is passed on sequentially from one client to the next (`net_glob_client.load_state_dict(w_client)`), a single server model; no averaging.
- **SFL-V1**: each client has its own server-side copy (`net_model_server[idx]`); after all clients finish, client sides and server sides are both averaged (`FedAvg`).
- **SFL-V2**: one shared server model is updated sequentially across all clients' batches; only client sides are averaged.

Split mechanism: the client forwards activations `fx`, detaches them, the server computes loss and returns `fx.grad`, the client calls `fx.backward(dfx)`. The test set is split IID across clients (`dataset_iid(dataset_test, 10)`, 1000 images each); the reported test accuracy is the unweighted mean of per-client accuracies. The non-IID train split is read from `cifar0.1.txt`.

## 3. What is new
This is a code base of known algorithms (FedAvg, split learning, SplitFed V1/V2). No new algorithm. The real contribution available to the paper is a controlled, reproducible comparison of all four under one budget, seed and model, across IID, the repository's partition and Dirichlet partitions, with repeated seeds, sensitivity to local epochs, and tests of the code (split equivalence, partition validity, determinism). It also records implementation findings (section 7) that affect interpretation.

## 4. Existing evidence
No logs, results, tests, plots or published numbers are in the repository. Scripts print per-round accuracy lists at the end but save nothing. `cifar0.1.txt` is a Python list of 10 index lists (not a dict), sizes 8920, 5929, 1384, 5749, 3899, 4493, 2122, 4612, 7607, 5285; total 50000 unique indices 0 to 49999 (checked with `ast.literal_eval`). Label distributions need CIFAR-10 labels and must be measured.

## 5. What could be measured
- Main comparison of FL/SL/V1/V2 on the file split and an IID split at a reduced identical budget (e.g. 10 clients, 1 local epoch, 15-20 rounds): accuracy curves and final accuracy, using a parameterised harness reproducing the scripts' logic.
- 3+ seeds, mean and std; Dirichlet alpha 0.1/0.5/1.0 plus IID for V1 and V2 (ideally all four); local epochs 1 vs 2 for an SFL variant.
- Per-client label histograms of each partition.
- Correctness script: client+server composition equals the full ResNet18 forward; output shapes; partition coverage (each index exactly once); determinism with the same seed.
- Wall-clock per round per algorithm.

## 6. Weak points
- Reduced budget vs 200 rounds and 5 local epochs; single dataset, single model; no reference numbers.
- The cut layer is degenerate (section 7): SFL differs from FL only through the final linear head, so V1/V2/FL differences may be small.
- Test accuracy mixes model states and averages clients unweighted; the repository uses seed 1234 only.
- FedAvg is unweighted although client sizes in the file split range from 1384 to 8920.
- Hyperparameters are untuned; no convergence-theory analysis despite the repository title.
- The scripts are global-state programs that run on import with no configuration, so a harness must be re-implemented and its equivalence argued.

## 7. Documentation vs code
- The README names no paper and does not describe the algorithms or the data format. The title says "Convergence Analysis" but there is no analysis code.
- Header comments of `v1`, `v2` and `sl` scripts say "HAM10000"; the code loads CIFAR-10 (`datasets.CIFAR10`).
- The client-side class holds the whole ResNet18 trunk (its `fc` is unused). `ResNet18_server_side.forward` applies only `avg_pool2d(x,4)`, flatten and `fc`; its conv layers are built but unused. The split is just before the linear head, not a mid-network cut.
- `num_classes=100` default is used for all models, so the head has 100 outputs for 10-class CIFAR-10.
- All four scripts load `cifar0.1.txt` with `eval`. Its name suggests Dirichlet 0.1, but the repository does not say how it was generated; `cifar_user_dataset` is a shard-based splitter, and a commented line mentions `beta=0.1.pkl`.
- The V2 script prints "SERVER V1" in its evaluation output. Server optimisers are re-created per batch (momentum reset) in V1 and V2.
- The client part is evaluated with a copy of the pre-aggregation global model, and FL also evaluates a copy of the pre-aggregation global model, so the reported round-r accuracy is largely that of the model before round r's aggregation.
- The `lr` variable is not used by the optimisers (0.01 is hard-coded); `local_ep = 5` is hard-coded inside the client classes.
