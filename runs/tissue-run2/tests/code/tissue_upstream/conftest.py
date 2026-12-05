import sys, hashlib
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src" / "tools"))
D = ROOT / "repo" / "TISSUE" / "tests" / "data"
REF = ROOT / "notebooks" / "readme_upstream" / "data"
OUT = ROOT / "tests" / "results" / "tissue_upstream"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def inputs():
    return dict(spatial_counts_path=str(D / "Spatial_count.txt"), spatial_loc_path=str(D / "Locations.txt"),
                rnaseq_counts_path=str(D / "scRNA_count.txt"))


async def call(name, args, expect_error=False):
    from fastmcp import Client
    from tissue_upstream import tissue_upstream_mcp
    async with Client(tissue_upstream_mcp) as c:
        if expect_error:
            with pytest.raises(Exception):
                await c.call_tool(name, args)
            return None
        r = await c.call_tool(name, args)
        return r.data
