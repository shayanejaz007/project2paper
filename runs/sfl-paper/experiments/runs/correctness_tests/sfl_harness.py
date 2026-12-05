"""Reimplementation of FL / SL / SFL-V1 / SFL-V2 (project/*.py) with configurable budget.
Model: CIFAR ResNet18 as in the repository; split after layer4 (client: conv1..layer4,
server: avgpool(4)+fc), as in the repository. Head has 10 classes."""
import argparse, ast, copy, json, os, random, time
import numpy as np, torch
from torch import nn
import torch.nn.functional as F
from torchvision import transforms, datasets
from torch.utils.data import DataLoader, Dataset


class Block(nn.Module):
    def __init__(s, i, o, stride=1):
        super().__init__()
        s.left = nn.Sequential(nn.Conv2d(i, o, 3, stride, 1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True),
                               nn.Conv2d(o, o, 3, 1, 1, bias=False), nn.BatchNorm2d(o))
        s.shortcut = nn.Sequential()
        if stride != 1 or i != o:
            s.shortcut = nn.Sequential(nn.Conv2d(i, o, 1, stride, bias=False), nn.BatchNorm2d(o))

    def forward(s, x):
        return F.relu(s.left(x) + s.shortcut(x))


class ClientNet(nn.Module):
    def __init__(s):
        super().__init__()
        s.inch = 64
        s.conv1 = nn.Sequential(nn.Conv2d(3, 64, 3, 1, 1, bias=False), nn.BatchNorm2d(64), nn.ReLU())
        s.layer1 = s.mk(64, 2, 1); s.layer2 = s.mk(128, 2, 2); s.layer3 = s.mk(256, 2, 2); s.layer4 = s.mk(512, 2, 2)

    def mk(s, c, n, stride):
        L = []
        for st in [stride] + [1] * (n - 1):
            L.append(Block(s.inch, c, st)); s.inch = c
        return nn.Sequential(*L)

    def forward(s, x):
        return s.layer4(s.layer3(s.layer2(s.layer1(s.conv1(x)))))


class ServerNet(nn.Module):
    def __init__(s, nc=10):
        super().__init__(); s.fc = nn.Linear(512, nc)

    def forward(s, x):
        return s.fc(F.avg_pool2d(x, 4).view(x.size(0), -1))


class Full(nn.Module):
    def __init__(s, nc=10):
        super().__init__(); s.client = ClientNet(); s.server = ServerNet(nc)

    def forward(s, x):
        return s.server(s.client(x))


class DS(Dataset):
    def __init__(s, d, idxs): s.d = d; s.idxs = list(idxs)
    def __len__(s): return len(s.idxs)
    def __getitem__(s, i): return s.d[s.idxs[i]]


def fedavg(ws):
    out = copy.deepcopy(ws[0])
    for k in out:
        if out[k].dtype.is_floating_point:
            out[k] = sum(w[k] for w in ws) / len(ws)
    return out


def get_data(root):
    mean, std = (0.4914, 0.4822, 0.4465), (0.2023, 0.1994, 0.2010)
    tr = transforms.Compose([transforms.RandomCrop(32, padding=4), transforms.RandomHorizontalFlip(),
                             transforms.ToTensor(), transforms.Normalize(mean, std)])
    te = transforms.Compose([transforms.ToTensor(), transforms.Normalize(mean, std)])
    return (datasets.CIFAR10(root, True, download=True, transform=tr),
            datasets.CIFAR10(root, False, download=True, transform=te))


def make_partition(split, ds_train, n, seed, repo_file, alpha=None):
    rng = np.random.RandomState(seed)
    if split == 'repo':
        with open(repo_file) as f:
            d = ast.literal_eval(f.read())
        items = d.items() if isinstance(d, dict) else enumerate(d)  # cifar0.1.txt is a list of 10 index lists
        return {int(k): sorted(int(i) for i in v) for k, v in items}
    if split == 'iid':
        perm = rng.permutation(len(ds_train)); k = len(perm) // n
        return {i: sorted(perm[i * k:(i + 1) * k].tolist()) for i in range(n)}
    if split == 'dirichlet':
        y = np.array(ds_train.targets); parts = [[] for _ in range(n)]
        for c in range(10):
            ids = rng.permutation(np.where(y == c)[0]); p = rng.dirichlet([alpha] * n)
            cuts = (np.cumsum(p) * len(ids)).astype(int)[:-1]
            for i, s in enumerate(np.split(ids, cuts)):
                parts[i] += s.tolist()
        return {i: sorted(parts[i]) for i in range(n)}
    raise ValueError(split)


def sgd(p):
    return torch.optim.SGD(p, lr=0.01, momentum=0.9, weight_decay=5e-4)


@torch.no_grad()
def evaluate(client, server, loader, dev):
    client.eval(); server.eval(); c = n = 0
    for x, y in loader:
        x, y = x.to(dev), y.to(dev)
        c += (server(client(x)).argmax(1) == y).sum().item(); n += len(y)
    return 100.0 * c / n


def split_step(c, s, oc, os_, x, y, crit):
    oc.zero_grad(); os_.zero_grad()
    fx = c(x); fxs = fx.clone().detach().requires_grad_(True)
    crit(s(fxs), y).backward(); os_.step()
    fx.backward(fxs.grad); oc.step()


def run(algo, a, dev, dtr, dte, parts, test_shards, test_loader):
    random.seed(a.seed); np.random.seed(a.seed); torch.manual_seed(a.seed); torch.cuda.manual_seed_all(a.seed)
    n = a.clients; crit = nn.CrossEntropyLoss()
    loaders = [DataLoader(DS(dtr, parts[i]), batch_size=128, shuffle=True) for i in range(n)]
    shard_loaders = [DataLoader(DS(dte, test_shards[i]), batch_size=100) for i in range(n)]
    gc = ClientNet().to(dev); gs = ServerNet().to(dev)
    g = Full().to(dev) if algo == 'fl' else None
    curve = []; t0 = time.time()
    for r in range(a.rounds):
        order = np.random.choice(range(n), n, replace=False)
        if algo == 'fl':
            ws = []
            for i in order:
                m = copy.deepcopy(g); m.train(); o = sgd(m.parameters())
                for _ in range(a.local_epochs):
                    for x, y in loaders[i]:
                        x, y = x.to(dev), y.to(dev); o.zero_grad(); crit(m(x), y).backward(); o.step()
                ws.append(copy.deepcopy(m.state_dict()))
            g.load_state_dict(fedavg(ws)); ec, es = g.client, g.server
        elif algo == 'sl':   # one client model passed on sequentially, one server model
            for i in order:
                gc.train(); gs.train(); oc, os_ = sgd(gc.parameters()), sgd(gs.parameters())
                for _ in range(a.local_epochs):
                    for x, y in loaders[i]:
                        split_step(gc, gs, oc, os_, x.to(dev), y.to(dev), crit)
            ec, es = gc, gs
        elif algo == 'v2':   # shared server updated sequentially; client sides averaged
            wc = []
            for i in order:
                c = copy.deepcopy(gc).train(); gs.train(); oc, os_ = sgd(c.parameters()), sgd(gs.parameters())
                for _ in range(a.local_epochs):
                    for x, y in loaders[i]:
                        split_step(c, gs, oc, os_, x.to(dev), y.to(dev), crit)
                wc.append(copy.deepcopy(c.state_dict()))
            gc.load_state_dict(fedavg(wc)); ec, es = gc, gs
        elif algo == 'v1':   # per-client server copies; both sides averaged
            wc, wsv = [], []
            for i in order:
                c = copy.deepcopy(gc).train(); s = copy.deepcopy(gs).train()
                oc, os_ = sgd(c.parameters()), sgd(s.parameters())
                for _ in range(a.local_epochs):
                    for x, y in loaders[i]:
                        split_step(c, s, oc, os_, x.to(dev), y.to(dev), crit)
                wc.append(copy.deepcopy(c.state_dict())); wsv.append(copy.deepcopy(s.state_dict()))
            gc.load_state_dict(fedavg(wc)); gs.load_state_dict(fedavg(wsv)); ec, es = gc, gs
        shard = [evaluate(ec, es, l, dev) for l in shard_loaders]
        glob = evaluate(ec, es, test_loader, dev)
        curve.append({'round': r + 1, 'shard_mean_acc': float(np.mean(shard)), 'global_acc': glob,
                      'elapsed_s': time.time() - t0})
        print(f"[{algo}] round {r+1}/{a.rounds} shard_mean={np.mean(shard):.2f} global={glob:.2f} "
              f"t={time.time()-t0:.0f}s", flush=True)
    return curve, time.time() - t0


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--algos', nargs='+', default=['fl', 'sl', 'v1', 'v2'])
    p.add_argument('--split', default='repo'); p.add_argument('--alpha', type=float, default=None)
    p.add_argument('--seed', type=int, default=1234); p.add_argument('--rounds', type=int, default=15)
    p.add_argument('--local_epochs', type=int, default=1); p.add_argument('--clients', type=int, default=10)
    p.add_argument('--out', required=True); p.add_argument('--data', default='data')
    p.add_argument('--repo_file', default='project/cifar0.1.txt')
    a = p.parse_args()
    dev = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    print('device', dev, torch.cuda.get_device_name(0) if dev.type == 'cuda' else '', 'torch', torch.__version__,
          flush=True)
    dtr, dte = get_data(a.data)
    parts = make_partition(a.split, dtr, a.clients, a.seed, a.repo_file, a.alpha)
    rng = np.random.RandomState(a.seed); perm = rng.permutation(len(dte)); k = len(perm) // a.clients
    shards = {i: perm[i * k:(i + 1) * k].tolist() for i in range(a.clients)}
    test_loader = DataLoader(dte, batch_size=500)
    ytr = np.array(dtr.targets)
    dist = {i: np.bincount(ytr[parts[i]], minlength=10).tolist() for i in parts}
    print('client sizes', {i: len(parts[i]) for i in parts}); print('label dist', dist)
    res = {'args': vars(a), 'label_dist': dist, 'algos': {}}
    os.makedirs(a.out, exist_ok=True)
    for al in a.algos:
        curve, secs = run(al, a, dev, dtr, dte, parts, shards, test_loader)
        res['algos'][al] = {'curve': curve, 'seconds': secs}
        json.dump(res, open(os.path.join(a.out, 'raw.json'), 'w'))
