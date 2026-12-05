import sys, json, time, threading, statistics as st, platform
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0, "project")
import requests, computeid
state = {"count": 0, "delay": 0.0}
lock = threading.Lock()
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def do_GET(self):
        with lock: state["count"] += 1
        if state["delay"]: time.sleep(state["delay"])
        pid = self.path.split("/")[3]
        b = json.dumps({"passport_id": pid, "status": "active", "signature_valid": True, "pq_signature_valid": True}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass
srv = ThreadingHTTPServer(("127.0.0.1", 0), H); port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{port}"
def summ(x): return {"median": st.median(x), "min": min(x), "max": max(x)}
out = {"scaling": [], "baseline": []}
REPS = 5
for delay_ms in (0, 5):
    state["delay"] = delay_ms / 1000
    for N in (1, 10, 50, 100, 200):
        client = computeid.ComputeIDClient(base_url=base)
        office = computeid.PassportOffice(client, "Org")
        for i in range(N): office.track(f"p{i}")
        office.get_active_agents()  # warmup
        walls, reqs, nact = [], [], []
        for _ in range(REPS):
            with lock: state["count"] = 0
            t = time.perf_counter(); a = office.get_active_agents(); w = (time.perf_counter() - t) * 1000
            walls.append(w); reqs.append(state["count"]); nact.append(len(a))
        r = {"delay_ms": delay_ms, "N": N, "requests": reqs, "active_returned": nact, "wall_ms": walls,
             "wall_summary": summ(walls), "per_request_ms_median": st.median(walls) / N}
        out["scaling"].append(r)
        print(f"delay={delay_ms}ms N={N} reqs={reqs} wall_ms median={r['wall_summary']['median']:.2f} min={r['wall_summary']['min']:.2f} max={r['wall_summary']['max']:.2f} per_req={r['per_request_ms_median']:.3f}", flush=True)
# baseline: per-call latency, 200 calls x 5 reps (each rep = mean over 200 calls)
K = 200
for delay_ms in (0, 5):
    state["delay"] = delay_ms / 1000
    sess = requests.Session()
    client = computeid.ComputeIDClient(base_url=base)
    url = lambda i: f"{base}/v1/agents/p{i}/verify"
    modes = {
      "requests.get": lambda i: requests.get(url(i), timeout=15).json(),
      "Session.get": lambda i: sess.get(url(i), timeout=15).json(),
      "client.verify_agent": lambda i: client.verify_agent(f"p{i}"),
    }
    res = {}
    for name, f in modes.items():
        for i in range(20): f(i)
        reps = []
        for _ in range(REPS):
            t = time.perf_counter()
            for i in range(K): f(i)
            reps.append((time.perf_counter() - t) * 1000 / K)
        res[name] = {"per_call_ms": reps, **summ(reps)}
        print(f"baseline delay={delay_ms}ms {name}: median={res[name]['median']:.3f} min={res[name]['min']:.3f} max={res[name]['max']:.3f} ms/call", flush=True)
    out["baseline"].append({"delay_ms": delay_ms, "K": K, "modes": res,
      "overhead_vs_requests_get_ms": res["client.verify_agent"]["median"] - res["requests.get"]["median"],
      "overhead_vs_Session_get_ms": res["client.verify_agent"]["median"] - res["Session.get"]["median"]})
    print("overhead vs requests.get:", out["baseline"][-1]["overhead_vs_requests_get_ms"], "vs Session.get:", out["baseline"][-1]["overhead_vs_Session_get_ms"])
out["env"] = {"python": platform.python_version(), "requests": requests.__version__, "os": platform.platform(), "sdk": computeid.__version__}
json.dump(out, open("raw.json", "w"), indent=1)
