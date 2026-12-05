import ast, sys, re, os, json, subprocess
root = sys.argv[1]
src = open(os.path.join(root, "computeid.py"), encoding="utf-8").read()
tree = ast.parse(src)
out = {"lines_total": len(src.splitlines())}
out["lines_nonblank"] = sum(1 for l in src.splitlines() if l.strip())
classes = [n for n in tree.body if isinstance(n, ast.ClassDef)]
out["classes"] = [c.name for c in classes]
out["n_classes"] = len(classes)
pub = {}
for c in classes:
    pub[c.name] = [f.name for f in c.body if isinstance(f, ast.FunctionDef) and (not f.name.startswith("_"))]
out["public_methods_by_class"] = {k: len(v) for k, v in pub.items()}
out["n_public_methods"] = sum(len(v) for v in pub.values())
out["n_public_methods_ComputeIDClient"] = len(pub.get("ComputeIDClient", []))
# endpoints: calls to self._request("VERB", path)
eps = set()
for n in ast.walk(tree):
    if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "_request" and len(n.args) >= 2:
        v, p = n.args[0], n.args[1]
        verb = v.value if isinstance(v, ast.Constant) else "?"
        if isinstance(p, ast.Constant): path = p.value
        elif isinstance(p, ast.JoinedStr):
            path = "".join(x.value if isinstance(x, ast.Constant) else "{}" for x in p.values)
        else: path = "?"
        eps.add((verb, path))
out["endpoints"] = sorted(f"{v} {p}" for v, p in eps)
out["n_endpoint_verb_path"] = len(eps)
out["n_distinct_paths"] = len({p for _, p in eps})
vc = {}
for v, _ in eps: vc[v] = vc.get(v, 0) + 1
out["verbs"] = vc
t = ast.parse(open(os.path.join(root, "tests", "test_computeid.py"), encoding="utf-8").read())
tests = []
for n in ast.walk(t):
    if isinstance(n, ast.FunctionDef) and n.name.startswith("test"): tests.append(n.name)
out["n_tests"] = len(tests)
out["n_test_classes"] = sum(1 for n in ast.walk(t) if isinstance(n, ast.ClassDef))
files = ["README.md", "INTEGRATION.md", "CHANGELOG.md", "computeid.py"]
names = ["ML-DSA-65", "ML-DSA-87", "Dilithium3", "Kyber768"]
txt = {f: open(os.path.join(root, f), encoding="utf-8").read() for f in files}
wp = os.path.join(root, "ComputeID-Whitepaper.pdf")
try:
    r = subprocess.run(["pdftotext", "-layout", wp, "-"], capture_output=True, timeout=120)
    r.stdout = r.stdout.decode("utf-8", "replace")
    if r.returncode == 0 and r.stdout.strip():
        txt["ComputeID-Whitepaper.pdf"] = r.stdout
        out["whitepaper_chars"] = len(r.stdout)
except Exception as e:
    out["whitepaper_error"] = str(e)
out["algorithm_occurrences"] = {f: {n: len(re.findall(re.escape(n), s)) for n in names} for f, s in txt.items()}
out["algorithm_other_terms"] = {f: {n: len(re.findall(n, s, re.I)) for n in ["RSA", "post-quantum", "hybrid", "Merkle", "immutable", "hash"]} for f, s in txt.items()}
out["source_imports"] = sorted({a.name.split('.')[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {n.module.split('.')[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module})
print(json.dumps(out, indent=2))
