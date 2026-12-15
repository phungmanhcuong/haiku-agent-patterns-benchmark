import json, glob, os, statistics as st, collections as C
def cost(r):
    us=r.get("usage") or {}; i=us.get("input_tokens") or 0; cr=us.get("cache_read_input_tokens") or 0
    cw=us.get("cache_creation_input_tokens") or 0; o=us.get("output_tokens") or 0
    big=(i+cr+cw)>100_000; pin=0.5 if big else 0.1; pout=2.5 if big else 0.5
    return (i*pin+cw*pin*1.25+cr*pin*0.1+o*pout)/1e6
tagcost=C.defaultdict(float); tagreq=C.Counter(); tagbig=C.Counter()
for pl in glob.glob("$WVA_ROOT/effort-*/proxy/requests.jsonl")+glob.glob("$WVA_L3/effort-*/proxy/requests.jsonl"):
    for l in open(pl):
        try: r=json.loads(l)
        except: continue
        if r.get("status")!=200: continue
        t=r.get("tag"); tagcost[t]+=cost(r); tagreq[t]+=1
        us=r.get("usage") or {}
        if sum((us.get(k) or 0) for k in ("input_tokens","cache_read_input_tokens","cache_creation_input_tokens"))>100_000: tagbig[t]+=1
rows=[]; MISM=[]
for f in glob.glob("$WVA_ROOT/effort-*/**/run[1-9]*/result.json",recursive=True)+glob.glob("$WVA_L3/effort-*/arm-*/*/run[1-3]/result.json"):
    try: d=json.load(open(f))
    except: continue
    if d.get("status") not in ("PASS","FAIL"): continue
    if any(m!="claude-haiku-5-5" for m in (d.get("answered") or [])): MISM.append(f); continue
    t=d.get("tag"); d["cost"]=d.get("cost_usd") if d.get("cost_usd") is not None else tagcost.get(t,0); d["req"]=tagreq.get(t,d.get("requests") or 0)
    d["big"]=tagbig.get(t,0); d["partial"]=(d.get("score") or {}).get("partial")
    rows.append(d)
def summ(key):
    g=C.defaultdict(list)
    for d in rows: g[key(d)].append(d)
    out={}
    for k,v in sorted(g.items()):
        n=len(v); p=sum(d["status"]=="PASS" for d in v); c=[d["cost"] for d in v]; s=[d["secs"] or 0 for d in v]
        out[" ".join(k)]=dict(n=n,pass_=p,rate=round(p/n,3),cost_med=round(st.median(c),4),cost_sum=round(sum(c),3),
            cost_per_pass=round(sum(c)/p,4) if p else None,secs_med=int(st.median(s)),req_med=int(st.median([d["req"] for d in v])),
            big_share=round(sum(d["big"] for d in v)/max(1,sum(d["req"] for d in v)),3))
    return out
res=dict(by_ladder_arm=summ(lambda d:(d["ladder"],d["arm"])),by_l3_arm_effort=summ(lambda d:(d["arm"],d["effort"]) if d["ladder"]=="L3" else ("x","x")),
         by_arm=summ(lambda d:(d["arm"],)), by_ladder_effort=summ(lambda d:(d["ladder"],d["effort"])), n=len(rows))
res["by_l3_arm_effort"].pop("x x",None)
res["by_l0_arm_effort"]=summ(lambda d:(d["arm"],d["effort"]) if d["ladder"]=="L0" else ("x","x")); res["by_l0_arm_effort"].pop("x x",None)
# answered model check
res["mismatch_excluded"]=len(MISM); res["models_answered"]=sorted({m for d in rows for m in (d.get("answered") or [])})
res["efforts_sent"]=sorted({m for d in rows for m in (d.get("efforts_sent") or [])})
json.dump(res,open(os.path.dirname(__file__)+"/agg.json","w"),indent=1)
for sec in ("by_ladder_arm","by_l3_arm_effort","by_l0_arm_effort"):
    print("==",sec)
    for k,v in res[sec].items(): print(f"{k:24s} n={v['n']:3d} pass={v['pass_']:3d} rate={v['rate']:.2f} med${v['cost_med']} $/pass={v['cost_per_pass']} medsecs={v['secs_med']} medreq={v['req_med']} big={v['big_share']}")
print("n",res["n"],res["mismatch_excluded"],res["models_answered"],res["efforts_sent"])
