"""Rebuild the whole index with the current tokenizer (run after tokenizer/stemmer changes).
Fast path: write postings into an unindexed table, then sort + index ONCE at the end (instead of
inserting 30M+ rows into a B-tree one by one, which gets slower and slower).
Usage: python reindex.py [--db index.db]"""
import argparse
import re
import time
from collections import Counter

import engine

ap = argparse.ArgumentParser()
ap.add_argument("--db", default="index.db")
a = ap.parse_args()
db = engine.connect(a.db)
db.execute("PRAGMA synchronous=OFF")
db.execute("PRAGMA temp_store=FILE")
db.execute("PRAGMA cache_size=-400000")        # ~400 MB page cache
t0 = time.time()
print("clearing old postings…", flush=True)
db.execute("DROP TABLE IF EXISTS postings")
db.execute("DROP TABLE IF EXISTS img_postings")
db.execute("DROP TABLE IF EXISTS p_raw")
db.execute("DROP TABLE IF EXISTS ip_raw")
db.execute("CREATE TABLE p_raw(term TEXT, doc INTEGER, tf INTEGER, field INTEGER)")
db.execute("CREATE TABLE ip_raw(term TEXT, img INTEGER)")
db.commit()

total = db.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
done, last = 0, 0
cur = db.execute("SELECT id, url, title, descr, body FROM pages ORDER BY id")
lens, buf = [], []
while True:
    rows = cur.fetchmany(500)
    if not rows:
        break
    w = db.cursor()
    for pid, url, title, descr, body in rows:
        fields = {0: engine.tokens((descr or "") + " " + (body or "")), 1: engine.tokens(title),
                  2: engine.tokens(re.sub(r"[/.:\-_?=&]", " ", url))}
        for f, toks in fields.items():
            buf.extend((t, pid, c, f) for t, c in Counter(toks).items())
        lens.append((len(fields[0]) + 1, pid))
    w.executemany("INSERT INTO p_raw VALUES(?,?,?,?)", buf)
    buf.clear()
    done += len(rows)
    if done - last >= 5000:
        last = done
        print(f"{done}/{total} pages  {int(time.time() - t0)} s", flush=True)
db.executemany("UPDATE pages SET indexed=1, len=? WHERE id=?", lens)
db.commit()

print("images…", flush=True)
titles = dict(db.execute("SELECT id, title FROM pages"))
ib = [(t, iid) for iid, page, alt in db.execute("SELECT id, page, alt FROM images")
      for t in set(engine.tokens((alt or "") + " " + (titles.get(page) or "")))]
db.executemany("INSERT INTO ip_raw VALUES(?,?)", ib)
db.commit()

print("sorting + building the index (one pass)…", flush=True)
db.execute("CREATE TABLE postings(term TEXT, doc INTEGER, tf INTEGER, field INTEGER, PRIMARY KEY(term, doc, field)) WITHOUT ROWID")
db.execute("INSERT OR REPLACE INTO postings SELECT term, doc, tf, field FROM p_raw ORDER BY term, doc, field")
db.execute("CREATE TABLE img_postings(term TEXT, img INTEGER, PRIMARY KEY(term, img)) WITHOUT ROWID")
db.execute("INSERT OR IGNORE INTO img_postings SELECT term, img FROM ip_raw ORDER BY term, img")
db.execute("DROP TABLE p_raw")
db.execute("DROP TABLE ip_raw")
db.commit()
print(f"postings built  {int(time.time() - t0)} s", flush=True)
print("anchor text…", flush=True)
engine.index_anchors(db)
print("PageRank…", flush=True)
engine.pagerank(db)
print("vocabulary (for Did you mean)…", flush=True)
engine.build_vocab(db)
db.execute("ANALYZE")
db.commit()
print("done", engine.stats(db), f"{int(time.time() - t0)} s", flush=True)
