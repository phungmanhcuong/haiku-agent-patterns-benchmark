import json,glob,collections as C,math
g=C.defaultdict(list)
for f in glob.glob("$WVA_L3/effort-*/arm-*/*/run[1-3]/result.json"):
    d=json.load(open(f))
    if d.get("status") not in ("PASS","FAIL"): continue
    if any(m!="claude-haiku-5-5" for m in (d.get("answered") or [])): continue
    p=(d.get("score") or {}).get("partial")
    g[(d["arm"],d["effort"])].append((d["status"]=="PASS", p, d.get("rung") or f.split('/')[-3]))
out={}
for k,v in sorted(g.items()):
    ps=[x[1] for x in v if x[1] is not None]
    rungs=C.defaultdict(list)
    for x in v: rungs[x[2]].append(x[0])
    out[" ".join(k)]=dict(partial=round(sum(ps)/len(ps),3) if ps else None, rungs_solved=sum(any(r) for r in rungs.values()), rungs=len(rungs))
    print(k, out[" ".join(k)])
json.dump(out,open("l3extra.json","w"))
