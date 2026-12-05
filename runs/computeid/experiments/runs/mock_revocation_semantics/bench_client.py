import sys, os, json, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "project"))
import computeid
from computeid import ComputeIDClient, AgentPassport, PassportOffice

STATE = {}   # (kind,id) -> dict
LOG = []
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, obj):
        b = json.dumps(obj).encode(); self.send_response(code)
        self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)
    def _route(self):
        p = self.path.split("?")[0].strip("/").split("/")
        kind = {"agents": "agent", "device-passports": "device", "workload-passports": "workload"}.get(p[1])
        return kind, p[2], p[3]
    def do_GET(self):
        kind, pid, act = self._route(); LOG.append(("GET", self.path))
        s = STATE.get((kind, pid))
        if s is None: return self._send(404, {"error": "not found"})
        self._send(200, dict(s, passport_id=pid))
    def do_DELETE(self):
        kind, pid, act = self._route(); LOG.append(("DELETE", self.path))
        n = int(self.headers.get("Content-Length", 0)); self.rfile.read(n)
        s = STATE.get((kind, pid))
        if s is None: return self._send(404, {"error": "not found"})
        s["status"] = "revoked"; self._send(200, dict(s, passport_id=pid))

srv = HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"
client = ComputeIDClient(api_key="k", base_url=base)
office = PassportOffice(client, "Org")

results = []
def case(name, fn, expected, kind_reqs=1):
    LOG.clear()
    try: actual = fn()
    except Exception as e: actual = f"EXC {e!r}"
    n = len(LOG)
    results.append(dict(case=name, expected=expected, actual=actual, ok=(actual == expected), requests=n, expected_requests=kind_reqs))
    print(json.dumps(results[-1]))

i = 0
for sig in (True, False):
    for pq in (True, False):
        for st in ("active", "revoked"):
            i += 1; pid = f"a{i}"
            STATE[("agent", pid)] = dict(signature_valid=sig, pq_signature_valid=pq, status=st, name="x")
            exp = sig and pq and st == "active"
            ap = AgentPassport(client, dict(passport_id=pid, status="active"))
            nm = f"sig={sig},pq={pq},{st}"
            case("AgentPassport.is_trusted "+nm, ap.is_trusted, exp)
            case("PassportOffice.is_trusted "+nm, lambda: office.is_trusted(pid), exp)

# stale-cache probe: passport object built with local status 'active', server revoked out-of-band
STATE[("agent","s1")] = dict(signature_valid=True, pq_signature_valid=True, status="active")
ap = AgentPassport(client, dict(passport_id="s1", status="active"))
case("seq: verify active", ap.is_trusted, True)
STATE[("agent","s1")]["status"] = "revoked"   # out-of-band server-side change
case("seq: out-of-band revoke, same object, is_trusted", ap.is_trusted, False)
case("seq: local .status property after is_trusted", lambda: ap.status, "revoked")
STATE[("agent","s1")]["status"] = "active"
case("seq: server restored active, is_trusted", ap.is_trusted, True)
STATE[("agent","s1")]["pq_signature_valid"] = False
case("seq: pq flag flipped false, is_trusted", ap.is_trusted, False)
STATE[("agent","s1")]["pq_signature_valid"] = True
# revoke through SDK then verify
STATE[("agent","s2")] = dict(signature_valid=True, pq_signature_valid=True, status="active")
ap2 = AgentPassport(client, dict(passport_id="s2", status="active"))
case("seq: before SDK revoke", ap2.is_trusted, True)
case("seq: SDK revoke() call", lambda: ap2.revoke("t")["status"], "revoked", 1)
case("seq: after SDK revoke, is_trusted", ap2.is_trusted, False)
# repeated calls: each hits the server
LOG.clear()
for _ in range(10): ap2.is_trusted()
print("10 repeated is_trusted calls -> requests:", len(LOG)); rep = len(LOG)
# device / workload verify via client
for kind, ver, rev in (("device", client.verify_device, client.revoke_device), ("workload", client.verify_workload, client.revoke_workload)):
    pid = kind+"1"; STATE[(kind, pid)] = dict(signature_valid=True, pq_signature_valid=True, status="active")
    case(f"{kind} verify status before revoke", lambda: ver(pid)["status"], "active")
    case(f"{kind} revoke", lambda: rev(pid)["status"], "revoked")
    case(f"{kind} verify status after revoke", lambda: ver(pid)["status"], "revoked")
k = sum(r["ok"] for r in results); n = len(results)
isn = [r for r in results if "is_trusted" in r["case"]]
summary = dict(cases_ok=k, cases_total=n, is_trusted_cases_ok=sum(r["ok"] for r in isn), is_trusted_cases_total=len(isn),
  requests_per_is_trusted=sorted({r["requests"] for r in isn}), repeated10_requests=rep,
  all_requests_match=all(r["requests"]==r["expected_requests"] for r in results))
print("SUMMARY", json.dumps(summary))
json.dump(dict(summary=summary, results=results), open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "raw.json"), "w"), indent=1)
