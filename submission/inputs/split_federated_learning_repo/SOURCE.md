# Source of this folder

This is the split federated learning repository provided by the instructor, the input of the
project2paper run in `runs/sfl-paper/`. It is an unmodified copy, exported with `git archive` at the
commit the run used. Only this `SOURCE.md` was added.

| | |
|---|---|
| Repository | https://github.com/TIANGeng708/Convergence-Analysis-of-Split-Federated-Learning-on-Heterogeneous-Data |
| Commit | `332a88f2fef7e32529fbe285438228b6e9eecf38` (2024-10-08, "Update README.md") |
| Related paper | P. Han, C. Huang, T. Geng, M. X. Tang, X. Liu. *Convergence Analysis of Split Federated Learning on Heterogeneous Data.* NeurIPS 2024. The repository carries this title. |
| License | The repository has no license file. It is included here only so this course submission is self-contained. |

Contents: `fl_cifar10.py` (FedAvg), `sl_cifar10.py` (split learning), `v1_cifar10.py` (SFL-V1),
`v2_cifar10.py` (SFL-V2), and `cifar0.1.txt` (the non-IID client split, 10 index lists).

To get the same files from GitHub:

```bash
git clone https://github.com/TIANGeng708/Convergence-Analysis-of-Split-Federated-Learning-on-Heterogeneous-Data
git -C Convergence-Analysis-of-Split-Federated-Learning-on-Heterogeneous-Data checkout 332a88f2fef7e32529fbe285438228b6e9eecf38
```
