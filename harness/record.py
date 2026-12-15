#!/usr/bin/env python3
"""record.py <run-dir> <effort> <ladder> <rung> <arm> <k> <tag> <proxy-log>: write <run-dir>/result.json.

status: PASS / FAIL (scored) | NO-RESULT (API error, rate limit or no model reply: rerun, not counted) |
        SCORER-ERROR (no score.json: rerun the scorer).
Usage and models come from the proxy log lines with this run's tag (every request of the run, subagents included).
"""
import json, os, sys

RD, E, L, R, A, K, TAG, PLOG = sys.argv[1:9]
res = dict(effort=E, ladder=L, rung=R, arm=A, run=int(K), tag=TAG)
rd = lambda f: open(os.path.join(RD, f)).read().strip() if os.path.exists(os.path.join(RD, f)) else None
st, en, rc = rd("start.ts"), rd("end.ts"), rd("rc")
res["secs"] = int(en) - int(st) if st and en else None
res["rc"] = int(rc) if rc not in (None, "") else None

reqs = []
if os.path.exists(PLOG):
    for l in open(PLOG):
        try:
            r = json.loads(l)
        except Exception:
            continue
        if r.get("tag") == TAG and r.get("asked"):
            reqs.append(r)
ok = [r for r in reqs if r.get("status") == 200]
u = lambda k: sum((r.get("usage") or {}).get(k) or 0 for r in ok)
res.update(requests=len(reqs), requests_ok=len(ok), http_errors=sorted({r.get("status") for r in reqs if r.get("status") != 200}),
           error_types=sorted({str(r.get("error")) for r in reqs if r.get("status") != 200}),
           asked=sorted({r.get("asked") for r in reqs}), answered=sorted({str(r.get("answered")) for r in ok}),
           efforts_sent=sorted({str(r.get("effort")) for r in ok}),
           input_tokens=u("input_tokens"), output_tokens=u("output_tokens"),
           cache_read=u("cache_read_input_tokens"), cache_write=u("cache_creation_input_tokens"))

# list-price cost equivalent (claude-haiku-5-5, claude-api skill table cached 2026-11-03): $0.10 in / $0.50 out per 1M
# for prompts up to 100K tokens, $0.50 / $2.50 beyond; cache write 1.25x input, cache read 0.1x input. Per request tier.
def _cost(r):
    us = r.get("usage") or {}; i = us.get("input_tokens") or 0; cr = us.get("cache_read_input_tokens") or 0
    cw = us.get("cache_creation_input_tokens") or 0; o = us.get("output_tokens") or 0
    big = (i + cr + cw) > 100_000; pin = 0.50 if big else 0.10; pout = 2.50 if big else 0.50
    return (i * pin + cw * pin * 1.25 + cr * pin * 0.1 + o * pout) / 1e6
res["cost_usd"] = round(sum(_cost(r) for r in ok), 4)
res["requests_over_100k"] = sum(1 for r in ok if sum(((r.get("usage") or {}).get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")) > 100_000)

# latency and concurrency (from the proxy log: ts = request start, secs = full duration, ttft = first byte)
import statistics as _st
if ok:
    lat = [r.get("secs") or 0 for r in ok]; tt = [r["ttft"] for r in ok if r.get("ttft") is not None]
    ev = sorted([(r["ts"], 1) for r in ok] + [(r["ts"] + (r.get("secs") or 0), -1) for r in ok])
    cur = peak = 0; busy = 0.0; area = 0.0; last = ev[0][0]
    for t, d in ev:
        if cur > 0:
            busy += t - last; area += cur * (t - last)
        cur += d; peak = max(peak, cur); last = t
    res.update(api_secs_total=round(sum(lat), 1), api_secs_median=round(_st.median(lat), 2),
               ttft_median=round(_st.median(tt), 3) if tt else None, ttft_p90=round(sorted(tt)[int(0.9 * (len(tt) - 1))], 3) if tt else None,
               peak_concurrency=peak, mean_concurrency=round(area / busy, 2) if busy else None,
               api_busy_secs=round(busy, 1))

# session facts (agent / orchestrator): tool calls, subagent calls, final result event
tools = sub = 0; final = None; edit_by_lead = 0
sj = os.path.join(RD, "session.jsonl")
if A in ("agent", "orchestrator", "parallel") and os.path.exists(sj):
    for l in open(sj, errors="replace"):
        try:
            ev = json.loads(l)
        except Exception:
            continue
        if ev.get("type") == "assistant":
            for c in (ev.get("message") or {}).get("content") or []:
                if c.get("type") == "tool_use":
                    tools += 1
                    if c.get("name") in ("Task", "Agent"):
                        sub += 1
                    if ev.get("parent_tool_use_id") is None and c.get("name") in ("Edit", "Write", "NotebookEdit"):
                        edit_by_lead += 1
        elif ev.get("type") == "result":
            final = ev
    res.update(tool_calls=tools, subagent_calls=sub, lead_edit_calls=edit_by_lead,
               final_is_error=(final or {}).get("is_error"), final_subtype=(final or {}).get("subtype"),
               num_turns=(final or {}).get("num_turns"))
if A == "workflow":
    cj = os.path.join(RD, "home", "calls.jsonl")
    calls = [json.loads(l) for l in open(cj)] if os.path.exists(cj) else []
    res.update(llm_calls=len(calls), call_errors=sum(1 for c in calls if c.get("is_error")))
    wj = os.path.join(RD, "home", "workflow.jsonl")
    steps = [json.loads(l) for l in open(wj)] if os.path.exists(wj) else []
    res["fix_rounds"] = sum(1 for s in steps if s.get("kind") == "fix")
    res["stop"] = next((s.get("reason") for s in steps if s.get("kind") == "stop"), "end" if any(s.get("kind") == "end" for s in steps) else "killed")

if A == "steps":   # long-task kit v2 runner driven by a planner (arms/steps)
    hd = os.path.join(RD, "home", "harness"); J = lambda f: json.load(open(os.path.join(hd, f))) if os.path.exists(os.path.join(hd, f)) else None
    plan, stt = J("steps.json") or {}, J("state.json") or {}
    al = open(os.path.join(hd, "arm.log")).read() if os.path.exists(os.path.join(hd, "arm.log")) else ""
    res.update(plan_steps=len(plan.get("steps") or []), plan_full_check=bool(plan.get("full_check")),
               steps_done=len(stt.get("completed") or {}), steps_failed={k: v.get("outcome") for k, v in (stt.get("failed") or {}).items()},
               runner_calls=stt.get("calls"), runner_cost_reported=stt.get("spent_usd"),
               full_check_dropped="full check red at base" in al, planned="no plan" not in al and bool(plan))

sc = None
if os.path.exists(os.path.join(RD, "score.json")):
    try:
        sc = json.load(open(os.path.join(RD, "score.json")))
    except Exception:
        sc = None
res["timeout"] = bool(res["secs"] and res["rc"] not in (0, None) and res["secs"] >= int(os.environ.get("WVA_LIMIT_HINT", "0") or 0) > 0)
api_fail = (not ok) or any(r.get("status") in (429, 529) for r in reqs[-3:]) or \
    (final and final.get("is_error") and any(w in str(final.get("result", "")).lower() for w in ("usage limit", "rate limit", "overloaded", "api error")))
if api_fail:
    res["status"] = "NO-RESULT"
elif sc is None:
    res["status"] = "SCORER-ERROR"
else:
    res["status"] = "PASS" if (sc.get("verdict") == "PASS" or sc.get("passed") is True) else "FAIL"
    res["verdict"] = sc.get("verdict")
    res["score"] = {k: sc.get(k) for k in ("total", "n_correct", "score", "hidden_failed", "n_new_failures", "tests_modified",
                                            "names_root_cause", "regression_test_catches_bug", "tests_ran", "passed_tests",
                                            "total_tests", "reward", "f2p", "n_f2p_failed", "n_p2p_failed", "partial", "p2p") if k in sc}
    if isinstance(sc.get("metrics"), dict):
        res["score"]["partial_score"] = sc["metrics"].get("partial_score")
        res["score"]["cycles"] = sc["metrics"].get("cycles")
json.dump(res, open(os.path.join(RD, "result.json"), "w"), indent=1)
