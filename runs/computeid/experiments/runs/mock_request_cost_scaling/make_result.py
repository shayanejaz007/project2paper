import json
r=json.load(open("raw.json")); m={}
for s in r["scaling"]:
    k=f"d{s['delay_ms']}ms_N{s['N']}"
    m[k+"_requests_per_call"]=s["requests"][0] if len(set(s["requests"]))==1 else s["requests"]
    m[k+"_wall_median_ms"]=round(s["wall_summary"]["median"],2)
    m[k+"_wall_min_ms"]=round(s["wall_summary"]["min"],2)
    m[k+"_wall_max_ms"]=round(s["wall_summary"]["max"],2)
    m[k+"_per_request_ms"]=round(s["per_request_ms_median"],3)
for b in r["baseline"]:
    d=b["delay_ms"]
    for n,v in b["modes"].items(): m[f"d{d}ms_{n}_median_ms"]=round(v["median"],3)
    m[f"d{d}ms_overhead_verify_agent_vs_requests_get_ms"]=round(b["overhead_vs_requests_get_ms"],3)
    m[f"d{d}ms_overhead_verify_agent_vs_Session_get_ms"]=round(b["overhead_vs_Session_get_ms"],3)
res={"id":"mock_request_cost_scaling","status":"completed",
"command":"cd experiments/runs/mock_request_cost_scaling && python -I bench_scaling.py 2>&1 | tee log.txt; python -I make_result.py",
"metrics":m,"log":"experiments/runs/mock_request_cost_scaling/log.txt",
"setup":f"{r['env']['os']}, Python {r['env']['python']}, requests {r['env']['requests']}, computeid SDK {r['env']['sdk']}; stdlib ThreadingHTTPServer HTTP/1.1 keep-alive on 127.0.0.1; 5 repetitions per N after one warm-up call; baseline = mean of 200 calls per repetition, 5 repetitions, after 20 warm-up calls. No random seeds.",
"deviations":"Script is bench_scaling.py in the run folder rather than tmp/bench_client.py. Added a requests.Session.get baseline since the SDK reuses a Session (plan only named requests.get).",
"notes":"get_active_agents issued exactly N sequential GETs per call (all 5 reps, all N, both delays) and returned N active records; wall time is linear in N: ~1.2-1.3 ms/request at zero delay, ~6.9 ms/request with 5 ms delay (about 1.9 ms fixed cost over delay). SDK overhead is negligible: verify_agent matches Session.get within ~0.02 ms; the negative overhead vs requests.get (no session, new TCP connection per call) is because that baseline lacks connection reuse, not SDK speedup. Loopback only; real-network latency not measured."}
json.dump(res,open("result.json","w"),indent=1)
json.dump({"id":res["id"],"summary":res["notes"],"metrics":m,"deviations":res["deviations"]},open("../../reports/mock_request_cost_scaling.json","w"),indent=1)
