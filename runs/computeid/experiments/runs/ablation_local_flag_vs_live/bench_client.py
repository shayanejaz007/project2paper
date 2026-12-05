import sys, os, json, threading, argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from computeid import ComputeIDClient, AgentPassport

STATE = {}; COUNT = {"n": 0}; SEQ = [0]
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, obj):
        b = json.dumps(obj).encode(); self.send_response(code)
        self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)
    def _body(self):
        n = int(self.headers.get("Content-Length") or 0); return json.loads(self.rfile.read(n) or b"{}")
    def do_POST(self):
        p = self.path.split("/")
        if self.path == "/v1/agents/register":
            d = self._body(); SEQ[0] += 1; pid = f"agt_{SEQ[0]}"
            STATE[pid] = {"passport_id": pid, "name": d["name"], "status": "active",
                          "signature_valid": True, "pq_signature_valid": True, "capabilities": d.get("capabilities", [])}
            self._send(200, STATE[pid])
        elif p[1] == "_admin":  # simulate server-side corruption of a signature flag
            d = self._body(); STATE[p[2]][d["flag"]] = False; self._send(200, {})
        else: self._send(404, {"error": "nf"})
    def do_GET(self):
        p = self.path.split("/")
        if len(p) == 5 and p[1] == "v1" and p[2] == "agents" and p[4] == "verify" and p[3] in STATE:
            COUNT["n"] += 1; self._send(200, STATE[p[3]])
        else: self._send(404, {"error": "nf"})
    def do_DELETE(self):
        p = self.path.split("/"); self._body()
        if p[4] == "revoke" and p[3] in STATE:
            STATE[p[3]]["status"] = "revoked"; self._send(200, STATE[p[3]])
        else: self._send(404, {"error": "nf"})

class LocalFlagPassport:
    """1.x-style baseline: is_trusted reads only attributes captured at issuance; never contacts server."""
    def __init__(self, data):
        self.status = data["status"]; self.sig = data["signature_valid"]; self.pq = data["pq_signature_valid"]
    def is_trusted(self): return self.sig and self.pq and self.status == "active"

def ablation():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    owner = ComputeIDClient(api_key="k-owner", base_url=url, timeout=5)
    other = ComputeIDClient(api_key="k-other", base_url=url, timeout=5)
    events = ["no_change"] * 8 + ["revoked_by_other"] * 6 + ["rsa_flag_fail"] * 3 + ["pq_flag_fail"] * 3
    import requests
    rows = []
    for i, ev in enumerate(events):
        live = AgentPassport.issue(owner, f"agent{i}", organization="Acme", capabilities=["read"])
        base = LocalFlagPassport(live.to_dict())
        if ev == "revoked_by_other": other.revoke_agent(live.passport_id, reason="other client")
        elif ev == "rsa_flag_fail": requests.post(f"{url}/_admin/{live.passport_id}", json={"flag": "signature_valid"})
        elif ev == "pq_flag_fail": requests.post(f"{url}/_admin/{live.passport_id}", json={"flag": "pq_signature_valid"})
        truth = STATE[live.passport_id]
        gt = truth["status"] == "active" and truth["signature_valid"] and truth["pq_signature_valid"]
        b, l = base.is_trusted(), live.is_trusted()
        rows.append({"i": i, "event": ev, "ground_truth": gt, "baseline": b, "live": l})
        print(json.dumps(rows[-1]))
    out = {"n": len(rows), "server_requests_for_live_checks": COUNT["n"]}
    for k in ("baseline", "live"):
        out[k + "_correct"] = sum(r[k] == r["ground_truth"] for r in rows)
        out[k + "_accuracy"] = out[k + "_correct"] / len(rows)
        out[k + "_false_trust"] = sum(r[k] and not r["ground_truth"] for r in rows)
        out[k + "_false_deny"] = sum((not r[k]) and r["ground_truth"] for r in rows)
    out["ground_truth_untrusted"] = sum(not r["ground_truth"] for r in rows)
    print("SUMMARY " + json.dumps(out)); srv.shutdown()
    json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "metrics.json"), "w"), indent=1)

ap = argparse.ArgumentParser(); ap.add_argument("--exp"); a = ap.parse_args()
if a.exp == "ablation": ablation()
else: sys.exit("unknown exp")
