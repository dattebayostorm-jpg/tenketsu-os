"""Tenketsu Search instant answers: calculator, unit converter, time/date, and a knowledge box from our own index
(Wikipedia pages we crawled). Everything runs locally; nothing is sent anywhere."""
import ast
import datetime as dt
import math
import operator
import re

# ---------------------------------------------------------------- calculator (safe: no eval of arbitrary code)
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv, ast.USub: operator.neg, ast.UAdd: operator.pos}
_FUN = {"sqrt": math.sqrt, "sin": lambda x: math.sin(math.radians(x)), "cos": lambda x: math.cos(math.radians(x)),
        "tan": lambda x: math.tan(math.radians(x)), "log": math.log10, "ln": math.log, "abs": abs, "round": round,
        "factorial": math.factorial, "cbrt": lambda x: math.copysign(abs(x) ** (1 / 3), x)}
_CONST = {"pi": math.pi, "e": math.e}


def _ev(n):
    if isinstance(n, ast.Expression):
        return _ev(n.body)
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
        return n.value
    if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
        a, b = _ev(n.left), _ev(n.right)
        if isinstance(n.op, ast.Pow) and abs(b) > 1000:
            raise ValueError("too big")
        return _OPS[type(n.op)](a, b)
    if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
        return _OPS[type(n.op)](_ev(n.operand))
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUN and len(n.args) == 1:
        x = _ev(n.args[0])
        if n.func.id == "factorial" and (x > 500 or x != int(x)):
            raise ValueError("bad factorial")
        return _FUN[n.func.id](int(x) if n.func.id == "factorial" else x)
    if isinstance(n, ast.Name) and n.id in _CONST:
        return _CONST[n.id]
    raise ValueError("not maths")


def calc(q):
    s = q.lower().strip().rstrip("=?").strip()
    s = re.sub(r"^(what is|what's|calculate|calc|solve)\s+", "", s)
    m = re.match(r"^([\d.]+)\s*%\s*of\s*([\d.]+)$", s)
    if m:
        return {"type": "calc", "expr": f"{m.group(1)}% of {m.group(2)}", "value": _fmt(float(m.group(1)) * float(m.group(2)) / 100)}
    s2 = s.replace("×", "*").replace("x", "*").replace("÷", "/").replace("^", "**").replace("√", "sqrt")
    s2 = re.sub(r"sqrt\s*(\d+(\.\d+)?)", r"sqrt(\1)", s2)
    s2 = re.sub(r"(\d+)!", r"factorial(\1)", s2)
    if not re.search(r"\d", s2) or not re.fullmatch(r"[\d\s.+\-*/%()a-z,]*", s2) or not re.search(r"[+\-*/%()]|sqrt|sin|cos|tan|log|ln|factorial|cbrt", s2):
        return None
    try:
        v = _ev(ast.parse(s2, mode="eval"))
    except Exception:
        return None
    return {"type": "calc", "expr": q.strip().rstrip("=").strip(), "value": _fmt(v)}


def _fmt(v):
    if isinstance(v, float):
        if v.is_integer() and abs(v) < 1e15:
            return f"{int(v):,}"
        return f"{v:,.10g}"
    return f"{v:,}"


# ---------------------------------------------------------------- unit converter
_U = {  # unit -> (kind, factor to base)
    "mm": ("len", 0.001), "millimeter": ("len", 0.001), "millimetre": ("len", 0.001), "cm": ("len", 0.01), "centimeter": ("len", 0.01),
    "centimetre": ("len", 0.01), "m": ("len", 1), "meter": ("len", 1), "metre": ("len", 1), "km": ("len", 1000), "kilometer": ("len", 1000),
    "kilometre": ("len", 1000), "in": ("len", 0.0254), "inch": ("len", 0.0254), "inches": ("len", 0.0254), "ft": ("len", 0.3048),
    "foot": ("len", 0.3048), "feet": ("len", 0.3048), "yd": ("len", 0.9144), "yard": ("len", 0.9144), "mi": ("len", 1609.344), "mile": ("len", 1609.344),
    "mg": ("mass", 1e-6), "g": ("mass", 0.001), "gram": ("mass", 0.001), "kg": ("mass", 1), "kilogram": ("mass", 1), "tonne": ("mass", 1000),
    "lb": ("mass", 0.45359237), "lbs": ("mass", 0.45359237), "pound": ("mass", 0.45359237), "oz": ("mass", 0.028349523), "ounce": ("mass", 0.028349523),
    "ml": ("vol", 0.001), "l": ("vol", 1), "liter": ("vol", 1), "litre": ("vol", 1), "gallon": ("vol", 3.785411784), "cup": ("vol", 0.24),
    "s": ("time", 1), "sec": ("time", 1), "second": ("time", 1), "min": ("time", 60), "minute": ("time", 60), "h": ("time", 3600), "hr": ("time", 3600),
    "hour": ("time", 3600), "day": ("time", 86400), "week": ("time", 604800), "year": ("time", 31557600),
    "b": ("data", 1), "byte": ("data", 1), "kb": ("data", 1e3), "mb": ("data", 1e6), "gb": ("data", 1e9), "tb": ("data", 1e12),
    "kmh": ("speed", 1 / 3.6), "kph": ("speed", 1 / 3.6), "mph": ("speed", 0.44704), "mps": ("speed", 1),
    "c": ("temp", None), "celsius": ("temp", None), "f": ("temp", None), "fahrenheit": ("temp", None), "k": ("temp", None), "kelvin": ("temp", None),
}


def _unit(u):
    u = u.lower().strip().rstrip(".").replace("°", "").replace("km/h", "kmh").replace("m/s", "mps")
    if u in _U:
        return u
    if u.endswith("es") and u[:-2] in _U:
        return u[:-2]
    if u.endswith("s") and u[:-1] in _U:
        return u[:-1]
    return None


def convert(q):
    m = re.match(r"^\s*(-?[\d.,]+)\s*([a-z°/]+)\s+(?:to|in|into|=)\s+([a-z°/]+)\s*\??$", q.lower())
    if not m:
        return None
    try:
        v = float(m.group(1).replace(",", ""))
    except ValueError:
        return None
    a, b = _unit(m.group(2)), _unit(m.group(3))
    if not a or not b or _U[a][0] != _U[b][0]:
        return None
    kind = _U[a][0]
    if kind == "temp":
        c = {"c": v, "celsius": v, "f": (v - 32) * 5 / 9, "fahrenheit": (v - 32) * 5 / 9, "k": v - 273.15, "kelvin": v - 273.15}[a]
        out = {"c": c, "celsius": c, "f": c * 9 / 5 + 32, "fahrenheit": c * 9 / 5 + 32, "k": c + 273.15, "kelvin": c + 273.15}[b]
    else:
        out = v * _U[a][1] / _U[b][1]
    return {"type": "convert", "expr": f"{m.group(1)} {m.group(2)}", "value": f"{_fmt(round(out, 6))} {m.group(3)}"}


# ---------------------------------------------------------------- time / date
_TZ = {"india": "Asia/Kolkata", "hyderabad": "Asia/Kolkata", "delhi": "Asia/Kolkata", "mumbai": "Asia/Kolkata", "tokyo": "Asia/Tokyo",
       "japan": "Asia/Tokyo", "london": "Europe/London", "uk": "Europe/London", "new york": "America/New_York", "usa": "America/New_York",
       "dubai": "Asia/Dubai", "singapore": "Asia/Singapore", "sydney": "Australia/Sydney", "paris": "Europe/Paris", "berlin": "Europe/Berlin",
       "germany": "Europe/Berlin", "china": "Asia/Shanghai", "beijing": "Asia/Shanghai", "california": "America/Los_Angeles",
       "los angeles": "America/Los_Angeles", "san francisco": "America/Los_Angeles", "moscow": "Europe/Moscow"}
# fixed offsets so it works even without tz database (Windows)
_OFF = {"Asia/Kolkata": 5.5, "Asia/Tokyo": 9, "Europe/London": 0, "America/New_York": -5, "Asia/Dubai": 4, "Asia/Singapore": 8,
        "Australia/Sydney": 11, "Europe/Paris": 1, "Europe/Berlin": 1, "Asia/Shanghai": 8, "America/Los_Angeles": -8, "Europe/Moscow": 3}


def clock(q):
    s = q.lower().strip().rstrip("?")
    if re.fullmatch(r"(what('s| is) )?(today'?s )?(the )?date( today)?|today'?s date|what day is (it )?today|today'?s? date|date today", s):
        d = dt.datetime.now()
        return {"type": "time", "expr": "Today", "value": d.strftime("%A, %d %B %Y")}
    m = re.fullmatch(r"(?:what(?:'s| is) )?(?:the )?(?:current )?time(?: now)?(?: in ([a-z ]+))?|([a-z ]+) time", s)
    if not m:
        return None
    place = (m.group(1) or m.group(2) or "").strip()
    if place and place not in _TZ:
        return None
    if not place:
        d = dt.datetime.now()
        return {"type": "time", "expr": "Time here", "value": d.strftime("%I:%M %p").lstrip("0"), "sub": d.strftime("%A, %d %B %Y")}
    tz = _TZ[place]
    try:
        from zoneinfo import ZoneInfo
        d = dt.datetime.now(ZoneInfo(tz))
    except Exception:
        d = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=_OFF[tz])
    return {"type": "time", "expr": f"Time in {place.title()}", "value": d.strftime("%I:%M %p").lstrip("0"), "sub": d.strftime("%A, %d %B")}


# ---------------------------------------------------------------- knowledge box (from our own Wikipedia pages)
def knowledge(db, q):
    s = re.sub(r"^(who|what|where) (is|are|was|were) (the |a |an )?", "", q.strip().lower().rstrip("?")).strip()
    s = re.sub(r"^(tell me about|define|meaning of|about) ", "", s).strip()
    if not s or len(s) > 60:
        return None
    cand = [s.title(), s.capitalize(), s.upper() if len(s) <= 5 else None]
    for t in [c for c in cand if c]:
        row = db.execute("SELECT url, title, body FROM pages WHERE title=? AND url LIKE '%wikipedia.org/wiki/%' LIMIT 1", (t + " - Wikipedia",)).fetchone()
        if row:
            break
    else:
        return None
    url, title, body = row
    name = title.replace(" - Wikipedia", "")
    text = re.sub(r"\[\s*[\w ]{1,12}\s*\]|﻿", "", body or "")
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r" ([,.;:)])", lambda m: m.group(1), text).replace("( ", "(")
    # the article's real first sentence looks like "India, officially the Republic of India, is a country ..."
    start = -1
    base = name.split(" (")[0]
    # the name, used as the subject: followed by "," or "(" or "is/was/are"
    for m in re.finditer(r"\b" + re.escape(base) + r"\b(?=\s*[,(]|\s+(?:is|was|are|were)\b)", text):
        ahead = text[m.start(): m.start() + 300]
        if re.search(r"\b(is|was|are|were) (a|an|the|one|also)\b", ahead) and "Jump to content" not in ahead and "disambiguation" not in ahead:
            start = m.start()
            break
    if start < 0:
        return None
    sents = re.split(r"(?<=[.!?])\s+(?=[A-Z])", text[start:start + 1500])
    summary = ""
    for x in sents:
        if summary and len(summary) + len(x) > 420:
            break
        summary += x + " "
    if len(summary) < 60:
        return None
    return {"type": "wiki", "title": name, "value": summary.strip()[:600], "url": url}


def instant(db, q):
    for fn in (calc, convert, clock):
        try:
            a = fn(q)
        except Exception:
            a = None
        if a:
            return a
    try:
        return knowledge(db, q)
    except Exception:
        return None
