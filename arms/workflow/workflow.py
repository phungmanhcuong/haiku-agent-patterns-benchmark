#!/usr/bin/env python3
"""Workflow arm: the code decides every step; the model only fills slots (no tools).

  gather (code)  -> PLAN call  (which files to read, which URLs to fetch, one check command)
  read/fetch (code) -> WRITE call (edits as search/replace or whole files)
  apply + run check (code) -> FIX rounds (see the check output, may ask for more files/URLs once per round,
                                          new edits, say done)
Stops when the model says done after a check it has seen, or after MAX_ROUNDS fix rounds, or near the time limit.
Usage: workflow.py <prompt.txt> <workspace> <ladder>
Every model call: `claude -p --tools ''` on the CLI's model (Haiku 5.5); effort is set by the proxy from the tag.
Calls are logged to $HOME/calls.jsonl, steps to $HOME/workflow.jsonl.
"""
import json, os, re, subprocess, sys, time, html

PROMPT_FILE, WS, LADDER = sys.argv[1], sys.argv[2], sys.argv[3]
HOME = os.environ["HOME"]
T0 = time.time()
LIMIT = int(os.environ.get("WVA_LIMIT", "2700"))
MAX_ROUNDS = 30 if LADDER == "L2" else 6 if LADDER == "L3" else 3
FILE_CAP, TOTAL_CAP, FETCH_CAP, CHECK_CAP = 60_000, 320_000, 20_000, 12_000
TASK = open(PROMPT_FILE).read()
m = re.search(r"`([^`/]+)/TASK\.md`", TASK)
RUNG = m.group(1) if m else "."


def log(kind, **kw):
    with open(os.path.join(HOME, "workflow.jsonl"), "a") as f:
        f.write(json.dumps(dict(t=round(time.time() - T0, 1), kind=kind, **kw)) + "\n")


def left():
    return LIMIT - (time.time() - T0)


def call(step, text):
    """One claude -p call, no tools. Returns parsed JSON object (or {} after one retry)."""
    for attempt in (1, 2):
        t = time.time()
        timeout = max(60, left() - 30)
        try:
            p = subprocess.run(["claude", "-p", "--model", "claude-haiku-5-5", "--tools", "", "--setting-sources", "user",
                                "--strict-mcp-config", "--output-format", "json"], input=text, capture_output=True,
                               text=True, timeout=timeout, cwd=WS)
            out = json.loads(p.stdout or "{}")
        except subprocess.TimeoutExpired:
            log("call", step=step, attempt=attempt, error="timeout"); return {}
        except Exception as e:
            out = {"is_error": True, "result": str(e)[:200]}
        res = out.get("result") or ""
        with open(os.path.join(HOME, "calls.jsonl"), "a") as f:
            f.write(json.dumps(dict(step=step, attempt=attempt, secs=round(time.time() - t, 1), is_error=out.get("is_error"),
                                    usage=out.get("usage"), models=list((out.get("modelUsage") or {}).keys()),
                                    chars_in=len(text), chars_out=len(res))) + "\n")
        obj = parse(res)
        if obj is not None:
            return obj
        text = text + "\n\nYour previous reply was not valid JSON. Reply again with ONLY the JSON object."
    return {}


def parse(s):
    for cand in re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", s, re.S) + [s[s.find("{"): s.rfind("}") + 1]]:
        try:
            o = json.loads(cand)
            if isinstance(o, dict):
                return o
        except Exception:
            pass
    return None


def tree():
    rows = []
    for root, dirs, files in os.walk(os.path.join(WS, RUNG)):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "__pycache__", ".venv", "target", ".pytest_cache")]
        for fn in files:
            p = os.path.relpath(os.path.join(root, fn), WS)
            try:
                rows.append(f"{p}  ({os.path.getsize(os.path.join(WS, p))} B)")
            except OSError:
                pass
            if len(rows) >= 2500:
                return "\n".join(rows) + "\n... (truncated)"
    return "\n".join(sorted(rows))


def grep_hits(task_md):
    words = sorted(set(w for w in re.findall(r"`([A-Za-z_][A-Za-z0-9_.]{3,60})`", task_md) if "/" not in w))[:25]
    out = []
    for w in words:
        try:
            r = subprocess.run(["grep", "-rn", "-I", "--exclude-dir=.git", "--exclude-dir=node_modules", "-m", "3", "-F",
                                w.split(".")[-1], RUNG], capture_output=True, text=True, timeout=30, cwd=WS)
            out += [l[:200] for l in r.stdout.splitlines()[:6]]
        except Exception:
            pass
    return "\n".join(out[:150])


def read_files(paths, budget=TOTAL_CAP):
    parts, used = [], 0
    for p in paths[:30]:
        fp = os.path.normpath(os.path.join(WS, p))
        if not fp.startswith(WS) or not os.path.isfile(fp):
            parts.append(f"=== {p}: (not found)"); continue
        s = open(fp, errors="replace").read()
        s = s[:FILE_CAP] + ("\n... (truncated)" if len(s) > FILE_CAP else "")
        if used + len(s) > budget:
            parts.append(f"=== {p}: (skipped, reading budget used up)"); continue
        used += len(s)
        parts.append(f"=== {p}\n" + "\n".join(f"{i+1:5d}| {l}" for i, l in enumerate(s.split("\n"))))
    return "\n\n".join(parts)


def fetch(urls):
    parts = []
    for u in urls[:10]:
        try:
            r = subprocess.run(["curl", "-sL", "--max-time", "25", "-A", "Mozilla/5.0", u], capture_output=True, timeout=40)
            t = r.stdout.decode("utf-8", "replace")
            t = re.sub(r"(?is)<(script|style).*?</\1>", " ", t); t = html.unescape(re.sub(r"<[^>]+>", " ", t))
            t = re.sub(r"\s+", " ", t)[:FETCH_CAP]
            parts.append(f"=== URL {u}\n{t}")
        except Exception as e:
            parts.append(f"=== URL {u}: fetch failed {e}")
    return "\n\n".join(parts)


def apply(obj):
    errs, changed = [], []
    for f in obj.get("files") or []:
        try:
            fp = os.path.normpath(os.path.join(WS, f["path"]))
            assert fp.startswith(os.path.join(WS, RUNG)), "outside the rung folder"
            os.makedirs(os.path.dirname(fp), exist_ok=True)
            open(fp, "w").write(f["content"]); changed.append(f["path"])
        except Exception as e:
            errs.append(f"file {f.get('path')}: {e}")
    for e in obj.get("edits") or []:
        try:
            fp = os.path.normpath(os.path.join(WS, e["path"]))
            assert fp.startswith(os.path.join(WS, RUNG)), "outside the rung folder"
            s = open(fp).read(); n = s.count(e["search"])
            if n != 1:
                errs.append(f"edit {e['path']}: search text found {n} times (must be exactly once)"); continue
            open(fp, "w").write(s.replace(e["search"], e["replace"])); changed.append(e["path"])
        except Exception as ex:
            errs.append(f"edit {e.get('path')}: {ex}")
    return changed, errs


def run_check(cmd):
    if not cmd:
        return "(no check command)"
    try:
        r = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True, cwd=WS,
                           timeout=max(30, min(900, left() - 120)))
        out = (r.stdout + "\n" + r.stderr)
        return f"$ {cmd}\nexit code {r.returncode}\n" + (out[-CHECK_CAP:] if len(out) > CHECK_CAP else out)
    except subprocess.TimeoutExpired:
        return f"$ {cmd}\nTIMEOUT"


FORMAT = """Reply with ONLY one JSON object (no prose), in a ```json block. Paths are from the repository root and must be
inside `{rung}/`."""
EDIT_SPEC = """  "edits": [{"path": "...", "search": "exact text that occurs once in the file", "replace": "new text"}],
  "files": [{"path": "...", "content": "the whole new file"}],"""

readme = read_files(["README.md"]); task_md = read_files([f"{RUNG}/TASK.md"])
base = f"{TASK}\n\n{readme}\n\n{task_md}\n\nFiles in {RUNG}/:\n{tree()}\n\nCode lines that mention names from TASK.md:\n{grep_hits(task_md)}"
log("start", rung=RUNG, ladder=LADDER, limit=LIMIT)

plan = call("plan", base + "\n\nYou cannot run tools. A program will act for you in fixed steps: now it can read files and fetch web pages for you; next you write the changes; then it runs ONE check command you choose and shows you the output; then you may fix.\n" + FORMAT.format(rung=RUNG) + """
{
  "read": ["paths of up to 30 files you need to read"],
  "fetch": ["URLs to fetch, only if the task needs web sources (up to 10)"],
  "check": "one shell command, run from the repository root, that verifies your work (tests, build, script), or empty",
  "approach": "two or three sentences"
}""")
check = plan.get("check") or ""
log("plan", read=plan.get("read"), fetch=plan.get("fetch"), check=check)
ctx = read_files(plan.get("read") or []) + ("\n\n" + fetch(plan["fetch"]) if plan.get("fetch") else "")

write = call("write", base + "\n\nFiles you asked to read:\n" + ctx + f"\n\nYour approach: {plan.get('approach','')}\n\nNow write ALL the changes the task needs. " + FORMAT.format(rung=RUNG) + "\n{\n" + EDIT_SPEC + '\n  "check": "the check command (may change)"\n}')
changed, errs = apply(write); check = write.get("check") or check
log("write", changed=changed, errors=errs)
all_changed = list(dict.fromkeys(changed))

for rnd in range(1, MAX_ROUNDS + 1):
    if left() < 180:
        log("stop", reason="time"); break
    out = run_check(check)
    log("check", round=rnd, cmd=check, tail=out[-300:])
    cur = read_files(all_changed[:20], budget=200_000)
    q = (base + "\n\nFiles you changed so far (current content):\n" + cur + "\n\nErrors applying your last changes:\n" +
         ("\n".join(errs) or "(none)") + "\n\nCheck output:\n" + out +
         f"\n\nFix round {rnd} of {MAX_ROUNDS}. Look at the check output. If the task is fully done and checked, set done to true and send no edits. Otherwise send the fixes. You may ask to read more files or fetch URLs: then send only \"read\"/\"fetch\" and you get one more reply in this round.\n"
         + FORMAT.format(rung=RUNG) + "\n{\n" + EDIT_SPEC + '\n  "read": [], "fetch": [], "check": "check command (may change)", "done": false\n}')
    fix = call(f"fix{rnd}", q)
    if (fix.get("read") or fix.get("fetch")) and not (fix.get("edits") or fix.get("files") or fix.get("done")):
        more = read_files(fix.get("read") or [], budget=200_000) + ("\n\n" + fetch(fix["fetch"]) if fix.get("fetch") else "")
        fix = call(f"fix{rnd}b", q + "\n\nFiles/pages you asked for:\n" + more + "\n\nNow send the fixes (or done).")
    changed, errs = apply(fix); check = fix.get("check") or check
    all_changed = list(dict.fromkeys(all_changed + changed))
    log("fix", round=rnd, changed=changed, errors=errs, done=fix.get("done"))
    if fix.get("done") and not changed:
        break
log("end", secs=round(time.time() - T0, 1), changed=all_changed)
print(json.dumps({"changed": all_changed}))
