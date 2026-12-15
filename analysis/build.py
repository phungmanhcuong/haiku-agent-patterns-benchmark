import json, glob, csv, os, re, shutil, sys
OUT = sys.argv[1]
B = "$WVA_ROOT"; L3 = "$WVA_L3"
os.makedirs(OUT + "/results", exist_ok=True)
F = ["ladder","effort","arm","rung","run","status","partial","f2p","n_f2p_failed","n_p2p_failed","secs","requests",
     "requests_over_100k","input_tokens","output_tokens","cache_read","cache_write","cost_usd","tool_calls",
     "subagent_calls","num_turns","timeout","models_answered","excluded"]
import collections as C
def cost(r):
    us=r.get("usage") or {}; i=us.get("input_tokens") or 0; cr=us.get("cache_read_input_tokens") or 0
    cw=us.get("cache_creation_input_tokens") or 0; o=us.get("output_tokens") or 0
    big=(i+cr+cw)>100_000; pin=0.5 if big else 0.1; pout=2.5 if big else 0.5
    return (i*pin+cw*pin*1.25+cr*pin*0.1+o*pout)/1e6, big
tc=C.defaultdict(float); tb=C.Counter()
for pl in glob.glob(B+"/effort-*/proxy/requests.jsonl")+glob.glob(L3+"/effort-*/proxy/requests.jsonl"):
    for l in open(pl):
        try: q=json.loads(l)
        except Exception: continue
        if q.get("status")!=200: continue
        c,b=cost(q); tc[q.get("tag")]+=c; tb[q.get("tag")]+=b
rows = []
files = glob.glob(B + "/effort-*/**/run[1-9]*/result.json", recursive=True) + glob.glob(L3 + "/effort-*/arm-*/*/run[1-3]/result.json")
for f in files:
    try: d = json.load(open(f))
    except Exception: continue
    if d.get("status") not in ("PASS", "FAIL"): continue
    sc = d.get("score") or {}
    ans = d.get("answered") or []
    r = {k: d.get(k) for k in F}
    r.update(partial=sc.get("partial"), f2p=sc.get("f2p"), n_f2p_failed=sc.get("n_f2p_failed"), n_p2p_failed=sc.get("n_p2p_failed"),
             models_answered=";".join(sorted(set(ans))),
             excluded="non-haiku-call" if any(m != "claude-haiku-5-5" for m in ans) else "")
    if r["cost_usd"] is None: r["cost_usd"]=round(tc.get(d.get("tag"),0),4)
    if r["requests_over_100k"] is None: r["requests_over_100k"]=tb.get(d.get("tag"),0)
    rows.append(r)
rows.sort(key=lambda r: (r["ladder"], r["effort"], r["arm"], str(r["rung"]), r["run"] or 0))
with open(OUT + "/results/runs.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=F); w.writeheader(); w.writerows(rows)
print("runs", len(rows), "excluded", sum(1 for r in rows if r["excluded"]))
# public PR metadata of the L3 tasks
rungs = json.load(open(L3 + "/ladder/rungs.json"))
rungs = rungs if isinstance(rungs, list) else list(rungs.values())
keep = [{k: r[k] for k in ("id","repo","pr","title","parent","oid","src","tests")} for r in rungs]
json.dump(keep, open(OUT + "/results/l3_tasks.json", "w"), indent=1)
