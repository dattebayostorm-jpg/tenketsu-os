"""Tenketsu Search web server (stdlib only).
  /                 search page        /api/search?q=..&p=1   JSON results
  /api/stats        index size         /api/suggest?q=..      title suggestions
Usage: python server.py [--db index.db] [--port 18790] [--host 127.0.0.1]"""
import argparse
import json
import os
import sqlite3
import threading
import time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

import answers
import engine

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "application/javascript", ".svg": "image/svg+xml",
         ".png": "image/png", ".json": "application/json"}
local = threading.local()
CACHE = {}
DB = "index.db"


def db():
    if not hasattr(local, "db"):
        # the OS ships its starter index in a read-only folder: open it "immutable" there (no -wal/-shm files needed)
        ro = "&immutable=1" if not os.access(os.path.dirname(os.path.abspath(DB)), os.W_OK) else ""
        local.db = sqlite3.connect(f"file:{DB}?mode=ro{ro}", uri=True, timeout=30, check_same_thread=False)
    return local.db


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False)
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def run_search(self, path, q, p):
        u_path = path
        d = db()
        if u_path == "/api/images":
            return (engine.search_images(d, q, 40, (p - 1) * 40))
        if u_path == "/api/news":
            r = engine.search_news(d, q, 10, (p - 1) * 10)
        else:
            r = engine.search(d, q, 10, (p - 1) * 10)
            if p == 1:
                r["answer"] = answers.instant(d, q)
        try:
            dym = engine.did_you_mean(d, q) if r["total"] < 30 or p == 1 else None
        except sqlite3.Error:
            dym = None
        if dym and dym != q.lower().strip():
            r["dym"] = dym
            if r["total"] == 0 or engine.has_unknown_word(d, q):   # a word we've never seen: show the fixed spelling's results
                r2 = engine.search(d, dym, 10, 0) if u_path == "/api/search" else engine.search_news(d, dym, 10, 0)
                r2["fixed_from"], r2["dym"] = q, dym
                if u_path == "/api/search":
                    r2["answer"] = answers.instant(d, dym)
                r = r2
        return r

    def do_GET(self):
        u = urlparse(self.path)
        qs = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path in ("/api/search", "/api/news", "/api/images"):
                q = qs.get("q", "")[:200]
                p = max(1, min(50, int(qs.get("p", 1) or 1)))
                key = (u.path, q.strip().lower(), p)
                hit = CACHE.get(key)
                if hit and time.time() - hit[0] < (300 if u.path == "/api/news" else 1800):
                    return self.send(200, hit[1])
                r = self.run_search(u.path, q, p)
                CACHE[key] = (time.time(), r)
                if len(CACHE) > 2000:
                    for k in sorted(CACHE, key=lambda k: CACHE[k][0])[:500]:
                        CACHE.pop(k, None)
                return self.send(200, r)
            if u.path == "/api/stats":
                return self.send(200, engine.stats(db()))
            if u.path == "/api/suggest":
                q = qs.get("q", "").strip()[:60]
                rows = db().execute("SELECT title FROM pages WHERE title LIKE ? ORDER BY rank DESC LIMIT 8", (q + "%",)).fetchall() if len(q) > 1 else []
                return self.send(200, [r[0] for r in rows])
            path = "index.html" if u.path in ("/", "/search") else u.path.lstrip("/")
            f = os.path.normpath(os.path.join(WEB, path))
            if not f.startswith(WEB) or not os.path.isfile(f):
                return self.send(404, {"error": "not found"})
            with open(f, "rb") as fh:
                return self.send(200, fh.read(), TYPES.get(os.path.splitext(f)[1], "application/octet-stream"))
        except Exception as e:
            return self.send(500, {"error": str(e)})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.path.join(HERE, "index.db"))
    ap.add_argument("--port", type=int, default=18790)
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    DB = a.db
    print(f"Tenketsu Search on http://{a.host}:{a.port}", flush=True)
    ThreadingHTTPServer((a.host, a.port), H).serve_forever()
