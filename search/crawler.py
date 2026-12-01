"""Tenketsu Search crawler: polite, multi-threaded, respects robots.txt, 1 request per host per second.
Usage: python crawler.py [--db index.db] [--max 20000] [--threads 12] [--hours 0]"""
import argparse
import queue
import re
import threading
import time
import urllib.robotparser
from urllib.parse import urljoin, urldefrag, urlparse

import requests
from bs4 import BeautifulSoup

import engine

UA = "TenketsuSearchBot/1.0 (+https://dattebayostorm-jpg.github.io/)"
SKIP_EXT = re.compile(r"\.(jpg|jpeg|png|gif|webp|svg|ico|pdf|zip|gz|tar|rar|7z|exe|msi|dmg|apk|mp3|mp4|avi|mov|webm|"
                      r"css|js|json|xml|woff2?|ttf|iso|bin|doc|docx|xls|xlsx|ppt|pptx)$", re.I)
SKIP_URL = re.compile(r"(login|signin|signup|logout|/cart|/checkout|action=edit|action=history|Special:|oldid=|"
                      r"diff=|printable=|/search\?|\?share=|replytocom)", re.I)

SEEDS = """https://en.wikipedia.org/wiki/Main_Page https://en.wikipedia.org/wiki/India https://en.wikipedia.org/wiki/Telangana
https://en.wikipedia.org/wiki/Artificial_intelligence https://en.wikipedia.org/wiki/Computer_science https://en.wikipedia.org/wiki/Mathematics
https://en.wikipedia.org/wiki/Physics https://en.wikipedia.org/wiki/Cricket https://en.wikipedia.org/wiki/Telugu_language
https://en.wikipedia.org/wiki/Python_(programming_language) https://en.wikipedia.org/wiki/Linux https://en.wikipedia.org/wiki/Operating_system
https://en.wikipedia.org/wiki/World_Wide_Web https://en.wikipedia.org/wiki/Space_exploration https://en.wikipedia.org/wiki/Biology
https://en.wikipedia.org/wiki/History_of_India https://en.wikipedia.org/wiki/Chemistry https://en.wikipedia.org/wiki/Economics
https://en.wikipedia.org/wiki/Football https://en.wikipedia.org/wiki/Music https://en.wikipedia.org/wiki/Film https://en.wikipedia.org/wiki/Anime
https://simple.wikipedia.org/wiki/Main_Page https://www.python.org/ https://docs.python.org/3/tutorial/index.html
https://developer.mozilla.org/en-US/docs/Web https://www.gnu.org/ https://www.kernel.org/ https://www.debian.org/
https://www.isro.gov.in/ https://www.nasa.gov/ https://www.who.int/ https://www.un.org/en/ https://www.rbi.org.in/
https://www.india.gov.in/ https://ncert.nic.in/ https://www.khanacademy.org/ https://ocw.mit.edu/ https://arxiv.org/
https://news.ycombinator.com/ https://www.bbc.com/news https://www.thehindu.com/ https://indianexpress.com/
https://www.espncricinfo.com/ https://github.com/trending https://stackoverflow.com/questions https://www.gutenberg.org/
https://www.britannica.com/ https://www.nationalgeographic.com/ https://www.imdb.com/chart/top/ https://www.w3schools.com/
https://www.geeksforgeeks.org/ https://www.ndtv.com/ https://timesofindia.indiatimes.com/ https://www.wikihow.com/Main-Page
https://dattebayostorm-jpg.github.io/ https://github.com/dattebayostorm-jpg/tenketsu-one
https://te.wikipedia.org/wiki/ https://hi.wikipedia.org/wiki/ https://www.eenadu.net/ https://www.sakshi.com/
https://telugu.oneindia.com/ https://www.bbc.com/telugu https://www.bbc.com/hindi https://www.amarujala.com/
https://www.bhaskar.com/ https://www.jagran.com/ https://www.andhrajyothy.com/ https://ntnews.com/
https://www.hindustantimes.com/ https://www.livemint.com/ https://www.indiatoday.in/ https://www.news18.com/
https://telanganatoday.com/ https://www.deccanchronicle.com/ https://apnews.com/ https://www.npr.org/
https://www.theguardian.com/international https://www.aljazeera.com/ https://unsplash.com/ https://commons.wikimedia.org/wiki/Main_Page
https://www.nationalgeographic.com/animals https://www.isro.gov.in/Gallery.html""".split()

NEWS_SEEDS = """https://www.bbc.com/news https://www.thehindu.com/ https://indianexpress.com/ https://www.ndtv.com/
https://timesofindia.indiatimes.com/ https://www.hindustantimes.com/ https://www.livemint.com/ https://www.indiatoday.in/
https://telanganatoday.com/ https://www.deccanchronicle.com/ https://apnews.com/ https://www.theguardian.com/international
https://www.aljazeera.com/ https://www.espncricinfo.com/ https://news.ycombinator.com/ https://www.npr.org/""".split()


def norm(u):
    u, _ = urldefrag(u.strip())
    p = urlparse(u)
    if p.scheme not in ("http", "https") or not p.netloc:
        return None
    if SKIP_EXT.search(p.path) or SKIP_URL.search(u) or len(u) > 300:
        return None
    return p._replace(netloc=p.netloc.lower()).geturl()


class Crawler:
    def __init__(self, dbpath, max_pages, threads, per_host_cap):
        self.db = engine.connect(dbpath)
        self.lock = threading.Lock()
        self.max_pages, self.threads, self.cap = max_pages, threads, per_host_cap
        self.robots, self.next_ok, self.host_count = {}, {}, {}
        self.sess = requests.Session()
        self.sess.headers.update({"User-Agent": UA, "Accept-Language": "en-IN,en;q=0.9,hi;q=0.6,te;q=0.5"})
        self.q = queue.Queue(maxsize=threads * 8)
        self.stop = False
        for host, n in self.db.execute("SELECT host, COUNT(*) FROM pages GROUP BY host"):
            self.host_count[host] = n
        with self.lock:
            self.db.execute("UPDATE frontier SET done=0 WHERE done=2")     # resume after an unclean stop
            self.db.executemany("INSERT OR IGNORE INTO frontier VALUES(?,0,?,0)", [(s, time.time()) for s in SEEDS])
            self.db.commit()

    def allowed(self, url):
        p = urlparse(url)
        base = f"{p.scheme}://{p.netloc}"
        rp = self.robots.get(base)
        if rp is None:
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = self.sess.get(base + "/robots.txt", timeout=10)
                rp.parse(r.text.splitlines() if r.status_code == 200 else [])
            except Exception:
                rp.parse([])
            self.robots[base] = rp
        return rp.can_fetch(UA, url)

    def wait_host(self, host):
        while True:
            with self.lock:
                now = time.time()
                t = self.next_ok.get(host, 0)
                if now >= t:
                    self.next_ok[host] = now + 1.0
                    return
            time.sleep(min(1.0, t - now))

    def pages(self):
        return self.db.execute("SELECT COUNT(*) FROM pages").fetchone()[0]

    def feeder(self):
        while not self.stop:
            with self.lock:
                rows = self.db.execute("SELECT url, depth FROM frontier WHERE done=0 ORDER BY depth, added LIMIT 400").fetchall()
                if rows:
                    self.db.executemany("UPDATE frontier SET done=2 WHERE url=?", [(u,) for u, _ in rows])
                    self.db.commit()
            if not rows:
                time.sleep(2)
                continue
            # interleave hosts so threads don't queue behind one site
            byhost = {}
            for u, d in rows:
                byhost.setdefault(urlparse(u).netloc, []).append((u, d))
            while byhost and not self.stop:
                for h in list(byhost):
                    self.q.put(byhost[h].pop(0))
                    if not byhost[h]:
                        del byhost[h]

    def worker(self):
        while not self.stop:
            try:
                url, depth = self.q.get(timeout=3)
            except queue.Empty:
                continue
            try:
                self.fetch(url, depth)
            except Exception:
                pass
            with self.lock:
                self.db.execute("UPDATE frontier SET done=1 WHERE url=?", (url,))

    def fetch(self, url, depth):
        host = urlparse(url).netloc
        news = engine.is_news(host.removeprefix("www."))
        if (self.host_count.get(host, 0) >= self.cap and not news) or not self.allowed(url):
            return
        self.wait_host(host)
        r = self.sess.get(url, timeout=15, allow_redirects=True, stream=True)
        ctype = r.headers.get("content-type", "")
        if r.status_code != 200 or "html" not in ctype:
            r.close()
            return
        raw = r.raw.read(2_000_000, decode_content=True)
        final = norm(r.url) or url
        soup = BeautifulSoup(raw, "html.parser")
        robots_meta = soup.find("meta", attrs={"name": re.compile("^robots$", re.I)})
        rm = (robots_meta.get("content") or "").lower() if robots_meta else ""
        title = (soup.title.get_text(" ", strip=True) if soup.title else "")[:200]
        d = soup.find("meta", attrs={"name": re.compile("^description$", re.I)}) or soup.find("meta", attrs={"property": "og:description"})
        descr = (d.get("content") or "")[:400] if d else ""
        links = []
        if "nofollow" not in rm:
            for a in soup.find_all("a", href=True):
                u = norm(urljoin(final, a["href"]))
                if u:
                    links.append((u, a.get_text(" ", strip=True)[:100]))
        # images worth searching: real content pictures with a description (alt text), not icons/logos/trackers
        imgs = []
        for im in soup.find_all("img"):
            src = im.get("src") or im.get("data-src") or ""
            alt = (im.get("alt") or "").strip()
            if not src or src.startswith("data:") or len(alt) < 4 or re.search(r"(logo|icon|sprite|pixel|avatar|badge|spinner|blank)", src, re.I):
                continue
            try:
                w = int(re.sub(r"\D", "", str(im.get("width") or "0")) or 0)
            except ValueError:
                w = 0
            if 0 < w < 120:
                continue
            imgs.append((urljoin(final, src)[:500], alt[:200]))
            if len(imgs) >= 12:
                break
        for t in soup(["script", "style", "noscript", "nav", "footer", "header", "aside", "form", "svg"]):
            t.decompose()
        body = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))[:60000]
        if "noindex" in rm or len(body) < 200:
            return
        with self.lock:
            old = self.db.execute("SELECT id FROM pages WHERE url=?", (final,)).fetchone()
            if old:
                if not engine.is_news(urlparse(final).netloc.removeprefix("www.")):
                    return
                # news pages change: refresh the text and re-index it
                pid = old[0]
                self.db.execute("UPDATE pages SET title=?, descr=?, body=?, fetched=?, indexed=0 WHERE id=?",
                                (title, descr, body, time.time(), pid))
                self.db.execute("DELETE FROM links WHERE src=?", (pid,))
            else:
                cur = self.db.execute("INSERT INTO pages(url, host, title, descr, body, fetched) VALUES(?,?,?,?,?,?)",
                                      (final, urlparse(final).netloc, title, descr, body, time.time()))
                pid = cur.lastrowid
            self.db.executemany("INSERT OR IGNORE INTO images(page, src, alt) VALUES(?,?,?)", [(pid, s, a) for s, a in imgs])
            self.host_count[host] = self.host_count.get(host, 0) + 1
            uniq = {}
            for u, a in links:
                uniq.setdefault(u, a)
            self.db.executemany("INSERT INTO links VALUES(?,?,?)", [(pid, u, a) for u, a in uniq.items()])
            if depth < 6:
                self.db.executemany("INSERT OR IGNORE INTO frontier VALUES(?,?,?,0)",
                                    [(u, depth + 1, time.time()) for u in list(uniq)[:150]])

    def run(self, hours):
        end = time.time() + hours * 3600 if hours else None
        ts = [threading.Thread(target=self.feeder, daemon=True)] + \
             [threading.Thread(target=self.worker, daemon=True) for _ in range(self.threads)]
        for t in ts:
            t.start()
        last_index = time.time()
        last_news = 0
        while True:
            if time.time() - last_news > 3600:          # every hour: re-visit news front pages so headlines stay fresh
                with self.lock:
                    self.db.executemany("INSERT OR REPLACE INTO frontier VALUES(?,0,?,0)", [(u, 0) for u in NEWS_SEEDS])
                    self.db.executemany("UPDATE frontier SET done=0, depth=1 WHERE url IN (SELECT dst FROM links l JOIN pages p "
                                        "ON p.id=l.src WHERE p.url=?) AND done=1", [(u,) for u in NEWS_SEEDS])
                last_news = time.time()
            time.sleep(5)
            with self.lock:
                self.db.commit()
                n = self.pages()
                while engine.index_pending(self.db):
                    pass
            if time.time() - last_index > 900:          # every 15 min: anchors + PageRank
                with self.lock:
                    engine.index_anchors(self.db)
                    engine.pagerank(self.db)
                last_index = time.time()
            if int(time.time()) % 60 < 5:
                print(time.strftime("%H:%M:%S"), engine.stats(self.db), flush=True)
            if n >= self.max_pages or (end and time.time() > end):
                break
        self.stop = True
        with self.lock:
            self.db.execute("UPDATE frontier SET done=0 WHERE done=2")
            while engine.index_pending(self.db):
                pass
            engine.index_anchors(self.db)
            engine.pagerank(self.db)
        print("done", engine.stats(self.db), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="index.db")
    ap.add_argument("--max", type=int, default=20000)
    ap.add_argument("--threads", type=int, default=12)
    ap.add_argument("--cap", type=int, default=1500, help="max pages per site")
    ap.add_argument("--hours", type=float, default=0)
    a = ap.parse_args()
    Crawler(a.db, a.max, a.threads, a.cap).run(a.hours)
