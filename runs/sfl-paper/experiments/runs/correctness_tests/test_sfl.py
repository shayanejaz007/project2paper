"""Correctness tests for the SFL code base. Run from the run-folder root:
python experiments/runs/correctness_tests/test_sfl.py --out experiments/runs/correctness_tests
Tests use (a) the repository's own classes (extracted from project/*.py with ast, without running the training
scripts) and (b) the harness (sfl_harness.py, a snapshot of the reimplementation used for the budgeted experiments)."""
import os
os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
import argparse, ast, copy, json, sys, platform, time
import numpy as np, torch
from torch import nn
import torch.nn.functional as F

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--data", default="tmp/data")
ap.add_argument("--project", default="project")
ap.add_argument("--seed", type=int, default=1234)
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sfl_harness as h

dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
torch.backends.cudnn.deterministic = True
torch.backends.cudnn.benchmark = False
torch.use_deterministic_algorithms(True, warn_only=True)
print("device", dev, torch.cuda.get_device_name(0) if dev.type == "cuda" else "", "torch", torch.__version__, flush=True)


def load_defs(fname, wanted):
    src = open(os.path.join(a.project, fname), encoding="utf-8").read()
    tree = ast.parse(src)
    keep = [n for n in tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef)) and n.name in wanted]
    ns = {"torch": torch, "nn": nn, "F": F, "copy": copy}
    exec(compile(ast.Module(keep, []), fname, "exec"), ns)
    return ns


v1 = load_defs("v1_cifar10.py", {"ResidualBlock", "ResNet18_client_side", "ResNet18_server_side", "FedAvg"})
fl = load_defs("fl_cifar10.py", {"ResidualBlock", "ResNet18", "FedAvg"})

results = {}


def record(name, passed, **kw):
    results[name] = {"passed": bool(passed), **kw}
    print("[%s] %s %s" % ("PASS" if passed else "FAIL", name, json.dumps(kw)[:400]), flush=True)


dtr, dte = h.get_data(a.data)
g = torch.Generator().manual_seed(a.seed)
bi = torch.randperm(len(dte), generator=g)[:64].tolist()
xb = torch.stack([dte[i][0] for i in bi]).to(dev)

# ---- Tests 1 and 2: split equivalence and shapes (repository classes, default num_classes=100 as in the code)
torch.manual_seed(a.seed)
full = fl["ResNet18"](fl["ResidualBlock"]).to(dev)
cl = v1["ResNet18_client_side"](v1["ResidualBlock"]).to(dev).eval()
sv = v1["ResNet18_server_side"](v1["ResidualBlock"]).to(dev).eval()
# give BN running statistics non-trivial values so the eval-mode equivalence is a real test
full.train()
with torch.no_grad():
    for _ in range(3):
        full(xb)
full.eval()
fs = full.state_dict()
cl.load_state_dict({k: v for k, v in fs.items() if not k.startswith("fc.")}, strict=False)
sv.fc.load_state_dict({"weight": fs["fc.weight"], "bias": fs["fc.bias"]})
miss = [k for k in cl.state_dict() if not k.startswith("fc.") and k not in fs]
with torch.no_grad():
    act = cl(xb)
    lo_split = sv(act)
    lo_full = full(xb)
d = (lo_split - lo_full).abs().max().item()
record("1_split_equivalence_repository_classes", d < 1e-4 and not miss, max_abs_logit_diff=d, batch=64,
       mode="eval", num_classes=int(lo_full.shape[1]), missing_keys=miss, tol=1e-4)
record("2_output_shapes_repository_classes",
       tuple(act.shape) == (64, 512, 4, 4) and tuple(lo_split.shape) == (64, 100) and tuple(lo_full.shape) == (64, 100),
       input=list(xb.shape), client_out=list(act.shape), server_out=list(lo_split.shape), full_out=list(lo_full.shape),
       note="repository classes default to num_classes=100 although CIFAR-10 has 10 classes")

# harness models (10 classes) against the repository classes
torch.manual_seed(a.seed)
hf = h.Full().to(dev)
hf.train()
with torch.no_grad():
    for _ in range(3):
        hf(xb)
hf.eval()
with torch.no_grad():
    ha = hf.client(xb)
    hl = hf.server(ha)
    cl2 = v1["ResNet18_client_side"](v1["ResidualBlock"]).to(dev).eval()
    sv2 = v1["ResNet18_server_side"](v1["ResidualBlock"], num_classes=10).to(dev).eval()
    r = cl2.load_state_dict(dict(hf.client.state_dict()), strict=False)
    sv2.fc.load_state_dict(hf.server.fc.state_dict())
    rl = sv2(cl2(xb))
d2 = (rl - hl).abs().max().item()
record("1b_harness_equals_repository_architecture", d2 < 1e-4 and not r.unexpected_keys, max_abs_logit_diff=d2,
       unexpected_keys=list(r.unexpected_keys), missing_keys_only=sorted(set(k.split(".")[0] for k in r.missing_keys)))
record("2b_output_shapes_harness", tuple(ha.shape) == (64, 512, 4, 4) and tuple(hl.shape) == (64, 10),
       client_out=list(ha.shape), server_out=list(hl.shape))

# ---- Tests 3 and 4: partitions
ytr = np.array(dtr.targets)
repo_file = os.path.join(a.project, "cifar0.1.txt")
parts = {"repo": h.make_partition("repo", dtr, 10, a.seed, repo_file),
         "iid": h.make_partition("iid", dtr, 10, a.seed, repo_file)}
for al in (0.1, 0.5, 1.0):
    parts["dirichlet_%s" % al] = h.make_partition("dirichlet", dtr, 10, a.seed, repo_file, al)
part_info = {}
for name, p in parts.items():
    allidx = np.concatenate([np.array(v) for v in p.values()])
    ok = len(allidx) == 50000 and len(np.unique(allidx)) == 50000 and allidx.min() == 0 and allidx.max() == 49999
    counts = {int(k): np.bincount(ytr[v], minlength=10).tolist() for k, v in p.items()}
    sizes = {int(k): len(v) for k, v in p.items()}
    part_info[name] = {"sizes": sizes, "label_counts": counts}
    record("3_partition_exact_cover_%s" % name, ok, total=int(len(allidx)), unique=int(len(np.unique(allidx))),
           n_clients=len(p), min_size=min(sizes.values()), max_size=max(sizes.values()))
raw = ast.literal_eval(open(repo_file).read())
record("3_repo_file_structure", isinstance(raw, (dict, list)) and len(raw) == 10, type=type(raw).__name__, n=len(raw))
rc = np.array([part_info["repo"]["label_counts"][k] for k in sorted(part_info["repo"]["label_counts"])])
record("4_repo_label_counts", rc.sum() == 50000, classes_per_client=[int((x > 0).sum()) for x in rc],
       client_sizes=[int(s) for s in rc.sum(1)], class_totals=[int(s) for s in rc.sum(0)],
       dominant_class_share=[round(float(x.max() / x.sum()), 4) for x in rc])


# ---- Test 6: FedAvg of identical models
def maxdiff(x, y):
    return max((x[k].float() - y[k].float()).abs().max().item() for k in x)


torch.manual_seed(a.seed)
m = fl["ResNet18"](fl["ResidualBlock"]).to(dev)
m.train()
with torch.no_grad():
    m(xb)
sd = m.state_dict()
ws = [copy.deepcopy(sd) for _ in range(5)]
d_repo = maxdiff(fl["FedAvg"](ws), sd)
d_harn = maxdiff(h.fedavg(ws), sd)
m2 = fl["ResNet18"](fl["ResidualBlock"]).to(dev)
sd2 = copy.deepcopy(m2.state_dict())
avg = fl["FedAvg"]([copy.deepcopy(sd), copy.deepcopy(sd2)])
exp_d = max((avg[k].float() - (sd[k].float() + sd2[k].float()) / 2).abs().max().item()
            for k in avg if sd[k].dtype.is_floating_point)
record("6_fedavg_identical_models", d_repo == 0.0 and d_harn == 0.0, max_abs_diff_repository_FedAvg=d_repo,
       max_abs_diff_harness_fedavg=d_harn, n_models=5)
record("6b_fedavg_mean_of_two", exp_d < 1e-6, max_abs_diff_to_elementwise_mean=exp_d)


# ---- Test 5: determinism (1 round per algorithm, same seed, run twice)
class Args:
    pass


args = Args()
args.seed = a.seed
args.clients = 10
args.rounds = 1
args.local_epochs = 1
test_loader = torch.utils.data.DataLoader(dte, batch_size=500)
rng = np.random.RandomState(a.seed)
perm = rng.permutation(len(dte))
shards = {i: perm[i * 1000:(i + 1) * 1000].tolist() for i in range(10)}
cap = {}
orig_eval = h.evaluate


def spy(client, server, loader, d):
    out = orig_eval(client, server, loader, d)
    cap["w"] = {**{"c." + k: v.detach().cpu().clone() for k, v in client.state_dict().items()},
                **{"s." + k: v.detach().cpu().clone() for k, v in server.state_dict().items()}}
    return out


h.evaluate = spy
det = {}
for algo in ["fl", "sl", "v1", "v2"]:
    runs = []
    for rep in range(2):
        t = time.time()
        curve, _ = h.run(algo, args, dev, dtr, dte, parts["repo"], shards, test_loader)
        runs.append((curve[-1]["global_acc"], curve[-1]["shard_mean_acc"], cap["w"]))
        print("  determinism %s rep%d acc=%s t=%.0fs" % (algo, rep, runs[-1][0], time.time() - t), flush=True)
    wd = max((runs[0][2][k].float() - runs[1][2][k].float()).abs().max().item() for k in runs[0][2])
    ad = abs(runs[0][0] - runs[1][0])
    sd_ = abs(runs[0][1] - runs[1][1])
    det[algo] = {"acc_run1": runs[0][0], "acc_run2": runs[1][0], "max_abs_acc_diff": ad,
                 "max_abs_shard_acc_diff": sd_, "max_abs_weight_diff": wd}
    record("5_determinism_%s" % algo, ad == 0 and sd_ == 0 and wd == 0, rounds=1, local_epochs=1, seed=a.seed, **det[algo])
h.evaluate = orig_eval

summary = {"setup": {"device": torch.cuda.get_device_name(0) if dev.type == "cuda" else "cpu", "torch": torch.__version__,
                     "python": platform.python_version(), "numpy": np.__version__, "platform": platform.platform(),
                     "seed": a.seed, "cudnn_deterministic": True, "use_deterministic_algorithms": True},
           "tests": results, "partitions": part_info,
           "n_pass": sum(r_["passed"] for r_ in results.values()), "n_tests": len(results)}
json.dump(summary, open(os.path.join(a.out, "tests.json"), "w"), indent=1)
print("%d/%d tests passed" % (summary["n_pass"], summary["n_tests"]))
