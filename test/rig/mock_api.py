# A tiny stand-in for the Messages API, to exercise the real Claude Code TUI without an account.
import json, sys, time, http.server, threading
LOG = open("/tmp/mock.log", "a", buffering=1)
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def _json(self, code, d):
        b = json.dumps(d).encode(); self.send_response(code); self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self): LOG.write("GET %s\n" % self.path); self._json(404, {"type": "error", "error": {"type": "not_found_error", "message": "nope"}})
    def do_HEAD(self): self.send_response(200); self.send_header("content-length", "0"); self.end_headers()
    def do_POST(self):
        n = int(self.headers.get("content-length") or 0); raw = self.rfile.read(n)
        if self.headers.get("content-encoding") == "gzip":
            import gzip; raw = gzip.decompress(raw)
        try: d = json.loads(raw)
        except Exception: d = {}
        if "/v1/messages" not in self.path: LOG.write("POST %s\n" % self.path); return self._json(404, {})
        if "count_tokens" in self.path: return self._json(200, {"input_tokens": 10})
        msgs = d.get("messages", []); last = msgs[-1] if msgs else {}
        if len(d.get("tools", [])) > 3: open("/tmp/mock-last.json", "wb").write(raw)
        if "editfile" in json.dumps(msgs[-1:]) and len(d.get("tools", [])) > 3: pass
        c = last.get("content", ""); text = ""; has_result = False
        if isinstance(c, str): text = c
        else:
            for b in c:
                if b.get("type") == "text" and "<system-reminder>" not in b["text"]: text += b["text"]
                if b.get("type") == "tool_result": has_result = True
        tools = [t.get("name") for t in d.get("tools", [])]
        def txt(m):
            c = m.get("content", ""); return c if isinstance(c, str) else " ".join(b.get("text", "") for b in c if b.get("type") == "text")
        near = " ".join(txt(m) for m in msgs[-2:])
        LOG.write("MSG model=%s n=%d tools=%d stream=%s result=%s text=%r\n" % (d.get("model"), len(msgs), len(tools), d.get("stream"), has_result, text[:160]))
        blocks = [("text", "تمام، هاي تجربة. The mock says hello. I have seen %d messages." % len(msgs))]; delay = 0
        if "slow" in near and tools and not has_result: delay = 12
        if "table" in near and tools:
            blocks = [("text", "## النتيجة\n\nلقيت **سببين** للبطء:\n\n1. الاستعلام بدون index على `orders.user_id`\n2. الكاش مطفي\n\n| الصفحة | قبل | بعد |\n|---|---|---|\n| /orders | 2.4s | 0.3s |\n\n```sql\nCREATE INDEX idx_orders_user ON orders(user_id);\n```\n\nبدك أطبّقه؟")]
        if "runcmd" in near and "Bash" in tools and not has_result:
            blocks = [("text", "بدي أشغّل أمر."), ("tool", {"name": "Bash", "input": {"command": "ssh prod-1 'uptime'", "description": "Check uptime on prod-1"}})]
        if "Bash" in tools and ("bashcmd " in text or ("bashcmd " in near and not has_result)):
            blocks = [("text", "I want to run it."), ("tool", {"name": "Bash", "input": {"command": (text if "bashcmd " in text else near).rsplit("bashcmd ", 1)[1].split("\n")[0], "description": "Test"}})]
        if "editfile" in near and "Write" in tools and not has_result:
            blocks = [("text", "I will write it."), ("tool", {"name": "Write", "input": {"file_path": near.split("editfile ")[1].split()[0], "content": "changed by claude\n"}})]
        if not d.get("stream"):
            return self._json(200, {"id": "msg_1", "type": "message", "role": "assistant", "model": d.get("model"), "content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn", "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}})
        self.send_response(200); self.send_header("content-type", "text/event-stream"); self.send_header("connection", "close"); self.end_headers()
        def ev(t, o): o["type"] = t; self.wfile.write(("event: %s\ndata: %s\n\n" % (t, json.dumps(o))).encode()); self.wfile.flush()
        try:
            ev("message_start", {"message": {"id": "msg_%d" % time.time_ns(), "type": "message", "role": "assistant", "model": d.get("model"), "content": [], "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 5, "output_tokens": 1}}})
            time.sleep(delay); stop = "end_turn"
            for i, (k, v) in enumerate(blocks):
                if k == "text":
                    ev("content_block_start", {"index": i, "content_block": {"type": "text", "text": ""}})
                    for w in v.split(" "): ev("content_block_delta", {"index": i, "delta": {"type": "text_delta", "text": w + " "}})
                else:
                    stop = "tool_use"
                    ev("content_block_start", {"index": i, "content_block": {"type": "tool_use", "id": "toolu_%d" % time.time_ns(), "name": v["name"], "input": {}}})
                    ev("content_block_delta", {"index": i, "delta": {"type": "input_json_delta", "partial_json": json.dumps(v["input"])}})
                ev("content_block_stop", {"index": i})
            ev("message_delta", {"delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 9}}); ev("message_stop", {})
        except (BrokenPipeError, ConnectionResetError): pass
        self.close_connection = True
http.server.ThreadingHTTPServer(("127.0.0.1", 8899), H).serve_forever()
