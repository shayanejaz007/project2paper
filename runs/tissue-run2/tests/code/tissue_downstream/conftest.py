import asyncio, hashlib, sys
from pathlib import Path
import pytest, anndata as ad

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src" / "tools"))
REF = ROOT / "notebooks/test_downstream/data/run1"
H5 = ROOT / "tests/data/tissue_downstream/adata_final.h5ad"
OUT = ROOT / "tests/results/tissue_downstream"
PRED = "spage_predicted_expression"


def call(name, args, expect_error=False):
    from fastmcp import Client
    from tissue_downstream import tissue_downstream_mcp

    async def run():
        async with Client(tissue_downstream_mcp) as c:
            return await c.call_tool(name, args, raise_on_error=not expect_error)
    r = asyncio.run(run())
    if expect_error:
        assert r.is_error
        return r
    return r.data


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def art(res, suffix):
    ps = [a["path"] for a in res["artifacts"] if a["path"].endswith(suffix)]
    assert len(ps) == 1 and Path(ps[0]).is_absolute() and Path(ps[0]).exists()
    return ps[0]


@pytest.fixture
def h5():
    return str(H5)


@pytest.fixture
def outdir(request):
    d = OUT / request.node.name.replace("[", "_").replace("]", "")
    d.mkdir(parents=True, exist_ok=True)
    return str(d)


@pytest.fixture
def no_obsm(tmp_path):
    a = ad.read_h5ad(H5)
    del a.obsm[PRED + "_lo"]
    p = tmp_path / "bad.h5ad"
    a.write_h5ad(p)
    return str(p)
