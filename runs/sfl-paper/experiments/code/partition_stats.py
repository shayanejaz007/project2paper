"""Partition label statistics for cifar0.1.txt, IID and Dirichlet splits (seed 1234, 10 clients).
Labels are read from the CIFAR-10 python tarball (train batches, in the order torchvision uses)."""
import argparse, ast, json, os, pickle, tarfile
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--tar", default="tmp/cifar.tar.gz")
ap.add_argument("--repo_split", default="project/cifar0.1.txt")
ap.add_argument("--seed", type=int, default=1234)
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
K, C = 10, 10

labels = []
with tarfile.open(a.tar) as t:
    for i in range(1, 6):
        d = pickle.load(t.extractfile(f"cifar-10-batches-py/data_batch_{i}"), encoding="bytes")
        labels += list(d[b"labels"])
labels = np.array(labels); N = len(labels)
print("train labels", N, np.bincount(labels))

def iid(seed):
    rng = np.random.RandomState(seed)
    p = rng.permutation(N)
    return [p[i::K] for i in range(K)]

def dirichlet(alpha, seed):
    rng = np.random.RandomState(seed)
    parts = [[] for _ in range(K)]
    for c in range(C):
        idx = rng.permutation(np.where(labels == c)[0])
        pr = rng.dirichlet([alpha] * K)
        cuts = (np.cumsum(pr) * len(idx)).astype(int)[:-1]
        for k, s in enumerate(np.split(idx, cuts)):
            parts[k] += s.tolist()
    return [np.array(p, dtype=int) for p in parts]

with open(a.repo_split) as f:
    d = ast.literal_eval(f.read())
repo = [np.array(sorted(d[k]), dtype=int) for k in (sorted(d) if isinstance(d, dict) else range(len(d)))]
assert len(repo) == K

splits = {"repo": repo, "iid": iid(a.seed)}
for al in (0.1, 0.5, 1.0):
    splits[f"dir{al}"] = dirichlet(al, a.seed)

res = {}
for name, parts in splits.items():
    allidx = np.concatenate(parts)
    cover = {"total_assigned": int(len(allidx)), "unique": int(len(np.unique(allidx))),
             "max_index": int(allidx.max()), "min_index": int(allidx.min())}
    M = np.array([np.bincount(labels[p], minlength=C) for p in parts])
    sizes = M.sum(1)
    P = M / sizes[:, None]
    tv = 0.5 * np.abs(P - 1 / C).sum(1)
    ncls = (P >= 0.01).sum(1)
    res[name] = {"coverage": cover, "client_sizes": sizes.tolist(), "count_matrix": M.tolist(),
                 "tv_per_client": tv.tolist(), "mean_tv": float(tv.mean()),
                 "classes_ge_1pct_per_client": ncls.tolist(), "mean_classes_ge_1pct": float(ncls.mean())}
    print(f"{name}: sizes={sizes.tolist()} unique={cover['unique']}/{cover['total_assigned']} "
          f"meanTV={tv.mean():.4f} meanClasses>=1%={ncls.mean():.2f}")
    print(M)
    fig, ax = plt.subplots(figsize=(5.2, 4.4))
    im = ax.imshow(M, cmap="viridis"); plt.colorbar(im, label="samples")
    for i in range(K):
        for j in range(C):
            ax.text(j, i, M[i, j], ha="center", va="center", fontsize=5.5,
                    color="w" if M[i, j] < M.max() * 0.6 else "k")
    ax.set_xlabel("class"); ax.set_ylabel("client"); ax.set_xticks(range(C)); ax.set_yticks(range(K))
    ax.set_title(name); fig.tight_layout(); fig.savefig(os.path.join(a.out, f"heatmap_{name}.png"), dpi=150); plt.close(fig)

json.dump({"seed": a.seed, "partitions": res}, open(os.path.join(a.out, "partition_stats.json"), "w"), indent=1)
metrics = {}
for n, r in res.items():
    metrics[f"{n}_mean_tv"] = r["mean_tv"]
    metrics[f"{n}_mean_classes_ge_1pct"] = r["mean_classes_ge_1pct"]
    metrics[f"{n}_min_client_size"] = min(r["client_sizes"])
    metrics[f"{n}_max_client_size"] = max(r["client_sizes"])
    metrics[f"{n}_unique_indices"] = r["coverage"]["unique"]
json.dump(metrics, open(os.path.join(a.out, "metrics.json"), "w"), indent=1)
