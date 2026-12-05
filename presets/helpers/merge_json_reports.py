"""Merge per-assignment JSON reports into one index keyed by an id.

Deterministic coordinator step (Paper2MCP: "Merge only the assigned current
reports/executed_notebook_<id>.json reports into reports/executed_notebooks.json").

usage: python merge_json_reports.py --pattern 'reports/executed_notebook_*.json' \
         --prefix executed_notebook_ --out reports/executed_notebooks.json [--only-ids-from reports/selection.json]
"""
import argparse
import glob
import json
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--pattern", required=True)
ap.add_argument("--prefix", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--only-ids-from", help="JSON with a 'tutorials' list; merge only those ids")
a = ap.parse_args()

wanted = None
if a.only_ids_from and Path(a.only_ids_from).exists():
    wanted = {t["id"] for t in json.loads(Path(a.only_ids_from).read_text(encoding="utf-8")).get("tutorials", [])}

merged = {}
for f in sorted(glob.glob(a.pattern)):
    key = Path(f).stem.removeprefix(a.prefix)
    if wanted is not None and key not in wanted:
        continue
    merged[key] = json.loads(Path(f).read_text(encoding="utf-8"))
if not merged:
    raise SystemExit(f"no reports matched {a.pattern}")
Path(a.out).write_text(json.dumps(merged, indent=2), encoding="utf-8")
print(f"merged {len(merged)} reports -> {a.out}: {', '.join(merged)}")
