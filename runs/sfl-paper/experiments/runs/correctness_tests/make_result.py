import json
t = json.load(open("experiments/runs/correctness_tests/tests.json"))
T = t["tests"]
m = {"tests_total": t["n_tests"], "tests_passed": t["n_pass"], "tests_failed": t["n_tests"] - t["n_pass"],
     "split_equivalence_max_abs_logit_diff_repo": T["1_split_equivalence_repository_classes"]["max_abs_logit_diff"],
     "split_equivalence_max_abs_logit_diff_harness": T["1b_harness_equals_repository_architecture"]["max_abs_logit_diff"],
     "fedavg_identical_max_abs_diff": T["6_fedavg_identical_models"]["max_abs_diff_repository_FedAvg"],
     "fedavg_mean_of_two_max_abs_diff": T["6b_fedavg_mean_of_two"]["max_abs_diff_to_elementwise_mean"]}
for k, v in T.items():
    m["pass_" + k] = 1 if v["passed"] else 0
for a in ("fl", "sl", "v1", "v2"):
    d = T["5_determinism_" + a]
    m["determinism_%s_max_abs_acc_diff" % a] = d["max_abs_acc_diff"]
    m["determinism_%s_max_abs_weight_diff" % a] = d["max_abs_weight_diff"]
    m["determinism_%s_acc" % a] = d["acc_run1"]
res = {"id": "correctness_tests", "status": "completed",
 "command": "tmp/venv/Scripts/python -u experiments/runs/correctness_tests/test_sfl.py --out experiments/runs/correctness_tests > experiments/runs/correctness_tests/log.txt 2>&1; python experiments/runs/correctness_tests/make_result.py",
 "metrics": m, "log": "experiments/runs/correctness_tests/log.txt",
 "setup": "RTX 3080 (10 GB, shared with other jobs), torch %s (CUDA 12.6 build) in a private venv, Python %s, numpy %s, Windows. Seed 1234; cudnn.deterministic=True, benchmark=False, use_deterministic_algorithms(True, warn_only). Fixed batch: 64 CIFAR-10 test images (seeded permutation). Determinism: 1 round, 1 local epoch, 10 clients, repo non-IID split, 4 algorithms x 2 repeats. Per-test details in tests.json."
   % (t["setup"]["torch"], t["setup"]["python"], t["setup"]["numpy"]),
 "deviations": "Script lives in experiments/runs/correctness_tests/ (not experiments/code/) because this run may only write there. Repository classes were extracted with ast from project/*.py (training scripts not executed). cifar0.1.txt is a list of 10 index lists, not a dict, so the harness snapshot (sfl_harness.py, copied from main_noniid_seed1234) was patched to accept lists; the first attempt crashed on this (log_attempt1_crash.txt). Runtime exceeded 30 min mainly from the slow CIFAR-10 download and a shared GPU (v1 determinism runs took 200 s and 147 s).",
 "notes": "16 of 17 checks pass. Split equivalence is exact (max abs logit diff 0.0) for repository classes and for the harness. Shapes: client output (B,512,4,4); repository classes default to num_classes=100, so the repository's server outputs 100 logits for CIFAR-10 (harness uses 10). All five partitions cover the 50000 indices exactly once. Repository non-IID split: client sizes 1384 to 8920, 3 to 9 classes per client, each class totals 5000. FAIL: test 6 (exact equality of FedAvg over 5 identical models) shows max abs diff 5.96e-08, i.e. one float32 rounding step from summing and dividing by 5; it is not exact, but is within 1e-6 and the mean-of-two test passes (diff 0.0). The criterion was exact equality as pre-written; it was not relaxed. Determinism: all four algorithms give identical weights (max abs diff 0.0) and accuracy across repeated runs under deterministic flags; after one round all accuracies are 10.0 (chance), so accuracy equality alone is weak evidence and the weight comparison is the informative one. Determinism holds with deterministic cuDNN flags on; it was not tested without them."}
json.dump(res, open("experiments/runs/correctness_tests/result.json", "w"), indent=1)
