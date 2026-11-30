"""Tenketsu Search engine core: tokenizer, SQLite store, inverted index, BM25F + PageRank ranking, snippets.
Written from scratch, Python standard library only."""
import html
import math
import re
import sqlite3
import time
import unicodedata
from collections import Counter, defaultdict

STOP = set("""a an and are as at be but by for from has have he her his i if in into is it its of on or our she so
that the their them then there these they this to was we were what when where which who will with you your not
do does did can could would should about after all also any been more most no only other out over some such than
up very just how why""".split())

WORD = re.compile(r"[^\W_]+", re.UNICODE)


def stem(w):
    """Small suffix stripper. Same function runs on documents and queries, so they always match."""
    if len(w) <= 4 or not w.isascii():
        return w
    for suf, rep in (("ational", "ate"), ("ization", "ize"), ("fulness", "ful"), ("iveness", "ive"), ("ingly", ""),
                     ("ments", "ment"), ("ies", "y"), ("sses", "ss"), ("ing", ""), ("edly", ""), ("ed", ""),
                     ("ly", ""), ("es", ""), ("s", "")):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)] + rep
    return w


def tokens(text, keep_stop=False):
    text = unicodedata.normalize("NFKC", text or "").lower()
    out = []
    for w in WORD.findall(text):
        if len(w) > 40 or (not keep_stop and w in STOP):
            continue
        out.append(stem(w))
    return out


SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS pages(id INTEGER PRIMARY KEY, url TEXT UNIQUE, host TEXT, title TEXT, descr TEXT,
  body TEXT, fetched REAL, indexed INTEGER DEFAULT 0, len INTEGER DEFAULT 0, rank REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS links(src INTEGER, dst TEXT, anchor TEXT);
CREATE INDEX IF NOT EXISTS links_dst ON links(dst);
CREATE INDEX IF NOT EXISTS links_src ON links(src);
CREATE TABLE IF NOT EXISTS frontier(url TEXT PRIMARY KEY, depth INTEGER, added REAL, done INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS frontier_todo ON frontier(done, depth, added);
CREATE TABLE IF NOT EXISTS postings(term TEXT, doc INTEGER, tf INTEGER, field INTEGER,
  PRIMARY KEY(term, doc, field)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
"""


def connect(path):
    db = sqlite3.connect(path, timeout=60, check_same_thread=False)
    db.executescript(SCHEMA)
    return db


# fields: 0 body, 1 title, 2 url words, 3 anchor text other pages used to link here
FIELD_W = {0: 1.0, 1: 4.0, 2: 3.0, 3: 2.5}


def index_pending(db, batch=500):
    rows = db.execute("SELECT id, url, title, descr, body FROM pages WHERE indexed=0 LIMIT ?", (batch,)).fetchall()
    for pid, url, title, descr, body in rows:
        fields = {0: tokens((descr or "") + " " + (body or "")), 1: tokens(title),
                  2: tokens(re.sub(r"[/.:\-_?=&]", " ", url))}
        db.execute("DELETE FROM postings WHERE doc=? AND field<3", (pid,))
        for f, toks in fields.items():
            db.executemany("INSERT OR REPLACE INTO postings VALUES(?,?,?,?)",
                           [(t, pid, c, f) for t, c in Counter(toks).items()])
        db.execute("UPDATE pages SET indexed=1, len=? WHERE id=?", (len(fields[0]) + 1, pid))
    db.commit()
    return len(rows)


def index_anchors(db):
    db.execute("DELETE FROM postings WHERE field=3")
    acc = defaultdict(Counter)
    for dst_id, anchor in db.execute("SELECT p.id, l.anchor FROM links l JOIN pages p ON p.url=l.dst WHERE l.anchor<>''"):
        acc[dst_id].update(tokens(anchor))
    for pid, cnt in acc.items():
        db.executemany("INSERT OR REPLACE INTO postings VALUES(?,?,?,3)",
                       [(t, pid, min(c, 20)) for t, c in cnt.most_common(60)])
    db.commit()


def pagerank(db, iters=30, d=0.85):
    ids = {u: i for i, u in db.execute("SELECT id, url FROM pages")}
    n = len(ids)
    if not n:
        return
    out = defaultdict(set)
    for src, dst in db.execute("SELECT src, dst FROM links"):
        j = ids.get(dst)
        if j is not None and j != src:
            out[src].add(j)
    nodes = list(ids.values())
    pr = {i: 1.0 / n for i in nodes}
    for _ in range(iters):
        nxt = {i: (1 - d) / n for i in nodes}
        dangling = sum(pr[i] for i in nodes if not out.get(i))
        for i, outs in out.items():
            share = d * pr.get(i, 0) / len(outs)
            for j in outs:
                nxt[j] += share
        for i in nodes:
            nxt[i] += d * dangling / n
        pr = nxt
    mx = max(pr.values())
    db.executemany("UPDATE pages SET rank=? WHERE id=?", [(v / mx, i) for i, v in pr.items()])
    db.execute("INSERT OR REPLACE INTO meta VALUES('ranked', ?)", (str(time.time()),))
    db.commit()


def _in(ids):
    return ",".join("?" * len(ids))


def search(db, q, limit=10, offset=0):
    t0 = time.time()
    qt = list(dict.fromkeys(tokens(q))) or list(dict.fromkeys(tokens(q, keep_stop=True)))
    if not qt:
        return {"q": q, "total": 0, "results": [], "ms": 0}
    N = db.execute("SELECT COUNT(*) FROM pages WHERE indexed=1").fetchone()[0] or 1
    avg = db.execute("SELECT AVG(len) FROM pages WHERE indexed=1").fetchone()[0] or 1
    k1, b = 1.2, 0.75
    score, hits = defaultdict(float), defaultdict(set)
    for t in qt:
        rows = db.execute("SELECT doc, tf, field FROM postings WHERE term=?", (t,)).fetchall()
        docs = {r[0] for r in rows}
        if not docs:
            continue
        idf = math.log(1 + (N - len(docs) + 0.5) / (len(docs) + 0.5))
        lens = dict(db.execute(f"SELECT id, len FROM pages WHERE id IN ({_in(docs)})", list(docs)).fetchall()) if len(docs) < 30000 else {}
        for doc, tf, field in rows:
            if field == 0:
                norm = tf * (k1 + 1) / (tf + k1 * (1 - b + b * (lens.get(doc) or avg) / avg))
            else:
                tf = min(tf, 3)
                norm = tf * (k1 + 1) / (tf + k1)
            score[doc] += FIELD_W[field] * idf * norm
            hits[doc].add(t)
    for doc in score:
        score[doc] *= 0.35 + 0.65 * (len(hits[doc]) / len(qt)) ** 2   # pages with ALL the words win
    ranked = sorted(score.items(), key=lambda x: -x[1])[:500]
    if not ranked:
        return {"q": q, "total": 0, "results": [], "ms": int((time.time() - t0) * 1000)}
    ids = [d for d, _ in ranked]
    info = {r[0]: r[1:] for r in db.execute(f"SELECT id, rank, host FROM pages WHERE id IN ({_in(ids)})", ids)}
    top = ranked[0][1] or 1
    ranked = sorted(((d, s / top + 0.25 * math.sqrt(info[d][0] or 0)) for d, s in ranked), key=lambda x: -x[1])
    seen, first, rest = Counter(), [], []           # at most 2 results per site up front (diversity)
    for d, s in ranked:
        h = info[d][1]
        (first if seen[h] < 2 else rest).append((d, s))
        seen[h] += 1
    ranked = first + rest
    out = []
    for d, s in ranked[offset: offset + limit]:
        url, title, descr, body = db.execute("SELECT url, title, descr, body FROM pages WHERE id=?", (d,)).fetchone()
        out.append({"url": url, "title": title or url, "snippet": snippet(descr, body, qt), "score": round(s, 4)})
    return {"q": q, "total": len(ranked), "results": out, "ms": int((time.time() - t0) * 1000)}


def snippet(descr, body, qt, width=240):
    text = re.sub(r"\s+", " ", body or "")
    low = text.lower()
    best, best_i = 0, 0
    for i in range(0, max(1, len(text) - width), 50):
        sc = sum(1 for t in qt if t in low[i:i + width])
        if sc > best:
            best, best_i = sc, i
    s = (descr or text)[:width] if best == 0 else text[best_i:best_i + width]
    s = html.escape(s)
    for t in sorted(set(qt), key=len, reverse=True):
        if len(t) > 2:
            s = re.sub(r"(?i)\b(" + re.escape(t) + r"\w*)", r"<b>\1</b>", s)
    return ("… " if best and best_i else "") + s + " …"


def stats(db):
    g = lambda sql: db.execute(sql).fetchone()[0]
    return {"pages": g("SELECT COUNT(*) FROM pages"), "indexed": g("SELECT COUNT(*) FROM pages WHERE indexed=1"),
            "sites": g("SELECT COUNT(DISTINCT host) FROM pages"), "queued": g("SELECT COUNT(*) FROM frontier WHERE done=0"),
            "terms": g("SELECT COUNT(DISTINCT term) FROM postings") if g("SELECT COUNT(*) FROM pages") < 200000 else None}
