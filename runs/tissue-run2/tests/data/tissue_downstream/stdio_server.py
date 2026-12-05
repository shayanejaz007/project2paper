import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src" / "tools"))
from tissue_downstream import tissue_downstream_mcp
if __name__ == "__main__":
    tissue_downstream_mcp.run()
