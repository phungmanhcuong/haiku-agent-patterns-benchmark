#!/usr/bin/env python3
"""Recording pass-through proxy: Claude Code CLI -> 127.0.0.1:PORT -> https://api.anthropic.com.

Forwards every request and reply unchanged (headers included, so the CLI's own auth passes through; headers are
never logged). Logs one JSON line per /v1/messages request to LOGDIR/requests.jsonl:
  tag (URL prefix /t/<tag>/; a tag '<effort>.<rest>' sets output_config.effort to <effort>), asked model, effort/thinking fields of the body,
  answered model, usage, stop reason, http status, seconds.
Usage: recproxy.py PORT LOGDIR
"""
import http.client, json, os, sys, threading, time, ssl
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(sys.argv[1]); LOGDIR = sys.argv[2]
LOG = os.path.join(LOGDIR, "requests.jsonl")
UP = "api.anthropic.com"
LEVELS = {"low", "medium", "high", "xhigh", "max"}
HOP = {"connection", "keep-alive", "proxy-connection", "transfer-encoding", "upgrade", "host", "content-length",
       "accept-encoding"}
lock = threading.Lock()
CTX = ssl.create_default_context()


def log(rec):
    with lock:
        with open(LOG, "a") as f:
            f.write(json.dumps(rec) + "\n")


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _proxy(self, method):
        t0 = time.time()
        n = int(self.headers.get("content-length") or 0)
        raw = self.rfile.read(n) if n else b""
        path = self.path
        tag = self.headers.get("x-wva-tag", "")
        if path.startswith("/t/"):
            _, _, tag, rest = path.split("/", 3)
            path = "/" + rest
        rec = {"ts": round(t0, 3), "tag": tag, "path": path.split("?")[0], "method": method}
        eff = tag.split(".", 1)[0] if tag.split(".", 1)[0] in LEVELS else None
        if path.startswith("/v1/messages") and raw and "count_tokens" not in path:
            try:
                b = json.loads(raw)
                rec["cli_effort"] = (b.get("output_config") or {}).get("effort")
                if eff:  # the CLI sends 'medium' for claude-haiku-5-5 whatever --effort says: set it here
                    b.setdefault("output_config", {})["effort"] = eff
                    raw = json.dumps(b).encode()
                rec.update(asked=b.get("model"), stream=b.get("stream"), max_tokens=b.get("max_tokens"),
                           thinking=b.get("thinking"), output_config=b.get("output_config"),
                           effort=b.get("effort") or (b.get("output_config") or {}).get("effort"),
                           n_msgs=len(b.get("messages") or []), n_tools=len(b.get("tools") or []))
            except Exception as e:
                rec["body_err"] = str(e)[:80]
        hdrs = {k: v for k, v in self.headers.items() if k.lower() not in HOP and k.lower() != "x-wva-tag"}
        hdrs["Host"] = UP
        try:
            c = http.client.HTTPSConnection(UP, 443, timeout=3000, context=CTX)
            c.request(method, path, body=raw if raw else None, headers=hdrs)
            r = c.getresponse()
        except Exception as e:
            rec.update(status=599, err=str(e)[:200], secs=round(time.time() - t0, 2))
            log(rec) if "asked" in rec else None
            self.send_response(502); self.send_header("content-length", "0"); self.end_headers()
            return
        self.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() not in HOP:
                self.send_header(k, v)
        self.send_header("transfer-encoding", "chunked")
        self.end_headers()
        buf = b""; usage = {}; model = None; stop = None
        ctype = r.getheader("content-type", "")
        while True:
            chunk = r.read1(65536) if hasattr(r, "read1") else r.read(65536)
            if not chunk:
                break
            if "ttft" not in rec:
                rec["ttft"] = round(time.time() - t0, 3)
            self.wfile.write(b"%x\r\n" % len(chunk) + chunk + b"\r\n"); self.wfile.flush()
            if "asked" in rec:
                buf += chunk
                if "event-stream" in ctype:
                    while b"\n\n" in buf:
                        ev, buf = buf.split(b"\n\n", 1)
                        for line in ev.split(b"\n"):
                            if line.startswith(b"data:"):
                                try:
                                    d = json.loads(line[5:])
                                except Exception:
                                    continue
                                if d.get("type") == "message_start":
                                    m = d.get("message", {}); model = m.get("model"); usage.update(m.get("usage") or {})
                                elif d.get("type") == "message_delta":
                                    usage.update(d.get("usage") or {}); stop = (d.get("delta") or {}).get("stop_reason")
        self.wfile.write(b"0\r\n\r\n"); self.wfile.flush()
        if "asked" in rec:
            if "event-stream" not in ctype:
                try:
                    d = json.loads(buf); model = d.get("model"); usage = d.get("usage") or {}; stop = d.get("stop_reason")
                    if r.status >= 400:
                        rec["error"] = (d.get("error") or {}).get("type")
                except Exception:
                    pass
            rec.update(status=r.status, answered=model, usage=usage, stop=stop, secs=round(time.time() - t0, 2))
            log(rec)

    def do_POST(self):
        self._proxy("POST")

    def do_GET(self):
        self._proxy("GET")


if __name__ == "__main__":
    os.makedirs(LOGDIR, exist_ok=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
