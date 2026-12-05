import sys, os, json, time, threading, socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0, os.path.abspath("project"))
import computeid
from computeid import ComputeIDClient, ComputeIDError
hits = []
class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def _go(self):
        n=int(self.headers.get("Content-Length") or 0)
        if n: self.rfile.read(n)
        hits.append(self.path)
        p=self.path.split("?")[0]
        def send(code, body=b"", ct="application/json"):
            self.send_response(code); self.send_header("Content-Type",ct)
            self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)
        if p=="/e400": send(400,json.dumps({"error":"bad workload_type"}).encode())
        elif p=="/e401": send(401,json.dumps({"error":"invalid key"}).encode())
        elif p=="/e404": send(404,json.dumps({"detail":"not found"}).encode())
        elif p=="/e500": send(500,json.dumps({"error":"boom"}).encode())
        elif p=="/e204": send(204)
        elif p=="/ok200text": send(200,b"<html>hi</html>","text/html")
        elif p=="/e500text": send(500,b"Internal Server Error","text/plain")
        elif p=="/slow": time.sleep(2.5); send(200,b"{}")
        elif p.endswith("/verify"): send(200,json.dumps({"signature_valid":True,"pq_signature_valid":True,"status":"active"}).encode())
        else: send(200,b"{}")
    do_GET=do_POST=do_DELETE=_go
srv=ThreadingHTTPServer(("127.0.0.1",0),H); srv.daemon_threads=True
threading.Thread(target=srv.serve_forever,daemon=True).start()
base=f"http://127.0.0.1:{srv.server_address[1]}"
s=socket.socket(); s.bind(("127.0.0.1",0)); dead=s.getsockname()[1]; s.close()
rows=[]
def case(name, path, expect, base_url=base, timeout=1, key="k"):
    c=ComputeIDClient(api_key=key, base_url=base_url, timeout=timeout)
    r={"case":name}
    try:
        out=c._request("GET",path); r.update(exc=None,result=repr(out),status_code=None,body_parsed=None)
    except ComputeIDError as e:
        r.update(exc=type(e).__name__,status_code=e.status_code,body_parsed=e.response_body is not None,msg=str(e)[:120],result=None)
    except Exception as e:
        r.update(exc=type(e).__name__,status_code=None,body_parsed=None,msg=str(e)[:120],result=None)
    r["expected"]=expect
    ok = (r["exc"]==expect["exc"] and r["status_code"]==expect.get("status_code") and
          (expect.get("body_parsed") is None or r["body_parsed"]==expect["body_parsed"]) and
          (expect.get("result") is None or r["result"]==expect["result"]))
    r["correct"]=bool(ok); rows.append(r); print(json.dumps(r))
E="ComputeIDError"
case("400_json","/e400",{"exc":E,"status_code":400,"body_parsed":True})
case("401_json","/e401",{"exc":E,"status_code":401,"body_parsed":True})
case("404_json_detail","/e404",{"exc":E,"status_code":404,"body_parsed":True})
case("500_json","/e500",{"exc":E,"status_code":500,"body_parsed":True})
case("204_empty","/e204",{"exc":None,"result":"None"})
case("200_nonjson","/ok200text",{"exc":E,"status_code":None})
case("500_nonjson","/e500text",{"exc":E,"status_code":500,"body_parsed":False})
t=time.time(); case("timeout_1s","/slow",{"exc":E,"status_code":None}); print("timeout elapsed",round(time.time()-t,2))
case("closed_port","/x",{"exc":E,"status_code":None},base_url=f"http://127.0.0.1:{dead}")
# no-key
hits.clear()
c=ComputeIDClient(base_url=base,timeout=1); nk={}
for nm,f in [("register_agent",lambda:c.register_agent("a")),("revoke_agent",lambda:c.revoke_agent("x")),
             ("log_agent_action",lambda:c.log_agent_action("x","a")),("register_device",lambda:c.register_device("d")),
             ("get_trust_score",lambda:c.get_trust_score("x","a"))]:
    try: f(); nk[nm]="no exception"
    except ComputeIDError as e: nk[nm]=f"ComputeIDError status={e.status_code}"
nokey_hits=len(hits); print("nokey",nk,"requests_received",nokey_hits)
hits.clear(); pub={}
for nm,f in [("verify_agent",lambda:c.verify_agent("p")),("verify_device",lambda:c.verify_device("p")),("verify_workload",lambda:c.verify_workload("p"))]:
    try: pub[nm]=f()
    except Exception as e: pub[nm]=f"ERR {e!r}"
print("public",pub,"requests_received",len(hits))
pub_ok=all(isinstance(v,dict) and v.get("status")=="active" for v in pub.values()) and len(hits)==3
n=len(rows); good=sum(r["correct"] for r in rows)
m={"cases_total":n,"cases_mapped_correctly":good,"nokey_methods_tested":len(nk),
   "nokey_requests_received":nokey_hits,"nokey_all_raise_ComputeIDError":all(v.startswith("ComputeIDError status=None") for v in nk.values()),
   "public_verify_without_key_ok":pub_ok,"public_verify_requests_received":len(hits)}
print(json.dumps(m))
json.dump({"rows":rows,"nokey":nk,"metrics":m},open(os.path.join("experiments","runs","mock_error_mapping","raw.json"),"w"),indent=1)
