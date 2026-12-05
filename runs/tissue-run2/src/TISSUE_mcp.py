"""TISSUE MCP server entry point (stdio)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastmcp import FastMCP

from tools.tissue_upstream import tissue_upstream_mcp
from tools.tissue_downstream import tissue_downstream_mcp

mcp = FastMCP(name="TISSUE")
mcp.mount(tissue_upstream_mcp)
mcp.mount(tissue_downstream_mcp)

if __name__ == "__main__":
    mcp.run()
