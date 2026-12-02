// Tenketsu Shell: desktop front-end. Talks only to shelld on 127.0.0.1 with the per-boot token.
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const H = { "X-TK": window.TK_TOKEN, "Content-Type": "application/json" };
const get = (p) => fetch("/api/" + p, { headers: H }).then((r) => r.json());
const post = (p, b) => fetch("/api/" + p, { method: "POST", headers: H, body: JSON.stringify(b || {}) }).then((r) => r.json());
let APPS = [], CONF = {}, WINS = [];

function toast(t) { const el = $("toast"); el.textContent = t; el.classList.add("on"); clearTimeout(el._t); el._t = setTimeout(() => el.classList.remove("on"), 2200); }
function icon(a, cls) {
  if (a && a.icon) return `<img class="${cls || ""}" src="/icon?p=${encodeURIComponent(a.icon)}" alt="">`;
  return `<span class="gl ${cls || ""}">${esc(((a && a.name) || "?")[0].toUpperCase())}</span>`;
}
function launch(a) { post("launch", { id: a.id }).then((r) => toast(r.ok ? "Opening " + a.name + "…" : "Couldn't open " + a.name)); closeAll(); }

// ---------------- clock / calendar ----------------
function trayTick() {
  const d = new Date();
  $("tbClock").innerHTML = d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit", hour12: !CONF.clock24 }) + "<br>" + d.toLocaleDateString();
  $("tbStatus").innerHTML = $("icNet").innerHTML + " " + $("icVol").innerHTML + " " + $("icBat").innerHTML;
}
function tick() {
  if (window.trayTick) try { trayTick(); } catch (_) {}
  const d = new Date();
  const t = d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit", hour12: !CONF.clock24 });
  $("clock").textContent = d.toLocaleDateString([], { weekday: "short", day: "numeric", month: "short" }) + "  " + t;
  $("date").textContent = d.toLocaleDateString([], { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  const h = d.getHours(), n = CONF.name ? ", " + CONF.name : "";
  $("hello").textContent = (h < 5 ? "Good night" : h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening") + n;
}
function calendar() {
  const d = new Date(), y = d.getFullYear(), m = d.getMonth(), first = new Date(y, m, 1).getDay(), days = new Date(y, m + 1, 0).getDate();
  let h = `<div style="font-weight:600;margin-bottom:8px">${d.toLocaleDateString([], { month: "long", year: "numeric" })}</div><div class="cal">`;
  h += ["S", "M", "T", "W", "T", "F", "S"].map((x) => `<b>${x}</b>`).join("");
  for (let i = 0; i < first; i++) h += "<span></span>";
  for (let i = 1; i <= days; i++) h += `<span class="${i === d.getDate() ? "today" : ""}">${i}</span>`;
  $("cal").innerHTML = h + "</div>";
}

// ---------------- dock ----------------
const CLASS_HINT = { "tk-files": "tenketsu-files", "tk-settings": "tenketsu-settings", "tk-search": "tenketsu-search", "tk-store": "tenketsu-store",
  "tenketsu-one": "tenketsu-one", "chromium": "chromium", "firefox-esr": "firefox", "xfce4-terminal": "xfce4-terminal", "org.gnome.Terminal": "gnome-terminal" };
function pinnedApps() { return (CONF.dock || []).map((id) => APPS.find((a) => a.id === id)).filter(Boolean); }
function renderDock() {
  const pins = pinnedApps(), used = new Set();
  $("pinned").innerHTML = "";
  for (const a of pins) {
    const hint = (CLASS_HINT[a.id] || a.id).toLowerCase();
    const ws = WINS.filter((w) => w.cls.includes(hint) || hint.includes(w.cls));
    ws.forEach((w) => used.add(w.id));
    const b = document.createElement("button");
    b.className = "dk" + (ws.length ? " run" : "") + (ws.some((w) => w.active) ? " act" : "");
    b.innerHTML = icon(a) + `<span class="tip">${esc(a.name)}</span>`;
    b.onclick = () => (ws.length ? post("win", { id: ws[0].id, op: "focus" }) : launch(a));
    $("pinned").appendChild(b);
  }
  $("running").innerHTML = "";
  for (const w of WINS.filter((w) => !used.has(w.id))) {
    const a = APPS.find((x) => (x.exec || "").toLowerCase().includes(w.cls) || x.id.toLowerCase().includes(w.cls));
    const b = document.createElement("button");
    b.className = "dk run" + (w.active ? " act" : "");
    b.innerHTML = icon(a || { name: w.title }) + `<span class="nm">${esc(w.title)}</span><span class="tip">${esc(w.title)}</span>`;
    b.onclick = () => post("win", { id: w.id, op: "focus" });
    $("running").appendChild(b);
  }
  const act = WINS.find((w) => w.active);
  $("focusTitle").textContent = act ? act.title : "";
}
let WS = { current: 0, count: 1 };
async function pollWins() {
  try {
    const [w, ws] = await Promise.all([get("windows"), get("workspaces")]);
    WS = ws; WINS = w.filter((x) => x.desk === WS.current || x.desk < 0);
    renderDock(); renderWs();
  } catch (_) {}
}
function renderWs() {
  if (WS.count < 2) { $("ws").innerHTML = ""; return; }
  $("ws").innerHTML = Array.from({ length: WS.count }, (_, k) => `<button data-ws="${k}" class="${k === WS.current ? "on" : ""}" title="Workspace ${k + 1}"></button>`).join("");
}
$("ws").onclick = (e) => { const b = e.target.closest("[data-ws]"); if (b) post("workspaces", { go: +b.dataset.ws }).then(pollWins); };

// ---------------- notification center ----------------
let seenN = 0;
async function notifs(open) {
  try {
    const list = await get("notifs");
    $("bellN").textContent = list.length > seenN ? String(list.length - seenN) : "";
    if (!open) return;
    seenN = list.length; $("bellN").textContent = "";
    $("nlist").innerHTML = list.length ? list.map((n) => `<div class="nt"><small>${esc(n.app)}</small><div><b>${esc(n.title)}</b></div>${n.body ? `<p>${esc(n.body)}</p>` : ""}</div>`).join("")
      : `<p style="color:var(--ink3)">No notifications.</p>`;
  } catch (_) {}
}
$("bell").onclick = (e) => { e.stopPropagation(); const h = $("notifs").classList.contains("hidden"); closeAll(); if (h) { $("notifs").classList.remove("hidden"); notifs(true); } };
$("nclear").onclick = () => post("notifs", { clear: true }).then(() => { seenN = 0; notifs(true); });

// ---------------- launcher ----------------
let sel = 0, results = [];
function openLauncher(q) {
  $("launcher").classList.remove("hidden");
  $("lIn").value = q || ""; $("lIn").focus(); filter();
}
function score(a, q) {
  const n = a.name.toLowerCase(), c = (a.comment + " " + a.cats.join(" ")).toLowerCase();
  if (n.startsWith(q)) return 3; if (n.includes(q)) return 2; if (c.includes(q)) return 1; return 0;
}
function filter() {
  const q = $("lIn").value.trim().toLowerCase();
  const list = q ? APPS.map((a) => [a, score(a, q)]).filter((x) => x[1]).sort((a, b) => b[1] - a[1]).map((x) => x[0]) : APPS;
  results = list; sel = 0;
  $("lApps").innerHTML = list.map((a, i) => `<button class="app${i === 0 && q ? " sel" : ""}" data-i="${i}" title="${esc(a.comment)}">${icon(a)}<span>${esc(a.name)}</span></button>`).join("");
  const raw = $("lIn").value.trim();
  let mathRow = "";
  if (/^[\d\s+\-*/().%^x×÷]+$/.test(raw) && /\d/.test(raw) && /[+\-*/%^x×÷]/.test(raw)) {
    try {
      const v = Function('"use strict";return (' + raw.replace(/×|x/g, "*").replace(/÷/g, "/").replace(/\^/g, "**") + ")")();
      if (typeof v === "number" && isFinite(v)) mathRow = `<button class="qi calc" data-act="copy" data-v="${v}">🧮 ${esc(raw)} =<span class="k">${(+v.toFixed(10)).toLocaleString()}</span></button>`;
    } catch (_) {}
  }
  clearTimeout(window._ff);
  if (raw.length > 1) window._ff = setTimeout(async () => {
    const fs = await get("findfiles?q=" + encodeURIComponent(raw)).catch(() => []);
    if ($("lIn").value.trim() !== raw || !fs.length) return;
    $("lQuick").insertAdjacentHTML("beforeend", fs.slice(0, 5).map((f) => `<button class="qi" data-act="file" data-p="${esc(f.path)}">${f.dir ? "📁" : "📄"} ${esc(f.name)}<span class="k">${esc(f.path.replace(/^\/home\/[^/]+/, "~"))}</span></button>`).join(""));
  }, 250);
  $("lQuick").innerHTML = mathRow + (raw ? `
    <button class="qi" data-act="web">🔎 Search the web for <b>${esc(raw)}</b><span class="k">Tenketsu Search</span></button>
    <button class="qi" data-act="one">✦ Ask Tenketsu One: <b>${esc(raw)}</b><span class="k">AI</span></button>` +
    (/^[\w-]+(\.[\w-]+)+(\/\S*)?$/.test(raw) ? `<button class="qi" data-act="url">🌐 Open <b>${esc(raw)}</b></button>` : "") : "");
}
function quick(act, raw) {
  if (act === "web") post("launch", { cmd: "open", arg: (CONF.search_url || "http://127.0.0.1:18790/") + "?q=" + encodeURIComponent(raw) });
  if (act === "one") post("launch", { cmd: "open", arg: "http://127.0.0.1:18765/one/?q=" + encodeURIComponent(raw) });
  if (act === "url") post("launch", { cmd: "open", arg: /^https?:/.test(raw) ? raw : "https://" + raw });
  closeAll();
}
$("lIn").oninput = filter;
$("lIn").onkeydown = (e) => {
  const raw = $("lIn").value.trim();
  if (e.key === "Escape") return closeAll();
  if (e.key === "Enter") { if (results.length && raw) launch(results[sel]); else if (raw) quick("web", raw); }
  if (["ArrowRight", "ArrowLeft", "ArrowDown", "ArrowUp"].includes(e.key) && results.length) {
    e.preventDefault();
    const cols = Math.max(1, Math.floor($("lApps").clientWidth / 112));
    sel += { ArrowRight: 1, ArrowLeft: -1, ArrowDown: cols, ArrowUp: -cols }[e.key];
    sel = Math.max(0, Math.min(results.length - 1, sel));
    $("lApps").querySelectorAll(".app").forEach((b, i) => b.classList.toggle("sel", i === sel));
    $("lApps").children[sel]?.scrollIntoView({ block: "nearest" });
  }
};
$("lApps").onclick = (e) => { const b = e.target.closest(".app"); if (b) launch(results[+b.dataset.i]); };
$("lQuick").onclick = (e) => {
  const b = e.target.closest(".qi"); if (!b) return;
  if (b.dataset.act === "copy") { navigator.clipboard?.writeText(b.dataset.v); toast("Copied " + b.dataset.v); return; }
  if (b.dataset.act === "file") { post("file", { op: "open", path: b.dataset.p }); closeAll(); return; }
  quick(b.dataset.act, $("lIn").value.trim());
};
$("launcher").onclick = (e) => { if (e.target.id === "launcher") closeAll(); };
$("menuBtn").onclick = $("allBtn").onclick = $("startBtn").onclick = () => openLauncher();
$("tbStatus").onclick = (e) => $("statusBtn").onclick(e);
$("tbBell").onclick = (e) => $("bell").onclick(e);
$("tbClock").onclick = (e) => $("clock").onclick(e);
$("ask").onsubmit = (e) => { e.preventDefault(); const v = $("askIn").value.trim(); $("askIn").value = ""; openLauncher(v); };

// ---------------- quick settings ----------------
function closeAll() { ["launcher", "quick", "cal", "notifs"].forEach((id) => $(id).classList.add("hidden")); }
$("statusBtn").onclick = (e) => { e.stopPropagation(); const h = $("quick").classList.contains("hidden"); closeAll(); if (h) { $("quick").classList.remove("hidden"); status(); tilesRefresh(); } };
$("clock").onclick = (e) => { e.stopPropagation(); const h = $("cal").classList.contains("hidden"); closeAll(); if (h) { calendar(); $("cal").classList.remove("hidden"); } };
document.addEventListener("click", (e) => { if (!e.target.closest(".pop") && !e.target.closest("#launcher")) ["quick", "cal", "notifs"].forEach((id) => $(id).classList.add("hidden")); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeAll(); });
$("sVol").oninput = (e) => post("volume", { pct: +e.target.value });
$("sBr").oninput = (e) => post("brightness", { pct: +e.target.value });
document.querySelectorAll("[data-p]").forEach((b) => (b.onclick = () => {
  const p = b.dataset.p;
  if (["reboot", "shutdown"].includes(p) && !confirm(p === "reboot" ? "Restart now?" : "Shut down now?")) return;
  post("power", { op: p });
}));
$("openSettings").onclick = () => { const a = APPS.find((x) => x.id === "tk-settings"); if (a) launch(a); };
$("tDnd").onclick = async (e) => {
  const t = e.currentTarget, on = !t.classList.contains("on");
  const r = await post("dnd", { on });
  t.classList.toggle("on", r.on); t.querySelector("small").textContent = r.on ? "On: pop-ups paused" : "Off";
};
async function tilesRefresh() {
  try {
    const t = await get("tiles");
    document.querySelectorAll("[data-tile]").forEach((b) => { const on = !!t[b.dataset.tile]; b.classList.toggle("on", on); b.querySelector("small").textContent = on ? "On" : "Off"; });
  } catch (_) {}
}
document.querySelectorAll("[data-tile]").forEach((b) => (b.onclick = async () => {
  const on = !b.classList.contains("on");
  if (b.dataset.tile === "night") await post("night", { on }); else await post("tiles", { what: b.dataset.tile, on });
  tilesRefresh();
}));
$("tRec").onclick = () => { post("device", { what: "recorder" }); closeAll(); };
$("tShot").onclick = () => { closeAll(); setTimeout(() => post("device", { what: "screenshot" }), 300); };
$("tWifi").onclick = async () => {
  const L = $("wifiList"); L.classList.toggle("hidden"); if (L.classList.contains("hidden")) return;
  L.innerHTML = "<small style='color:var(--ink3)'>Scanning…</small>";
  const nets = await get("wifi/list");
  L.innerHTML = nets.length ? "" : "<small style='color:var(--ink3)'>No networks found</small>";
  for (const n of nets) {
    const b = document.createElement("button");
    b.innerHTML = `<span>${n.inuse ? "✓ " : ""}${esc(n.ssid)}</span><span>${n.secure ? "🔒 " : ""}${n.signal}%</span>`;
    b.onclick = async () => {
      const pw = n.secure && !n.inuse ? prompt("Password for " + n.ssid) : null;
      if (n.secure && !n.inuse && !pw) return;
      toast("Connecting to " + n.ssid + "…");
      const r = await post("wifi/connect", { ssid: n.ssid, password: pw });
      toast(r.ok ? "Connected to " + n.ssid : "Couldn't connect"); status();
    };
    L.appendChild(b);
  }
};
const svg = (d) => `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">${d}</svg>`;
async function status() {
  try {
    const s = await get("status");
    const w = s.wifi || {};
    $("icNet").innerHTML = w.wired ? svg('<rect x="3" y="14" width="18" height="6" rx="1"/><path d="M7 14V9h10v5M12 9V4"/>') :
      svg(w.ssid ? '<path d="M2 9a15 15 0 0 1 20 0M5 12.5a10 10 0 0 1 14 0M8.5 16a5 5 0 0 1 7 0"/><circle cx="12" cy="19" r="1"/>' : '<path d="M2 9a15 15 0 0 1 20 0" opacity=".35"/><path d="M4 4l16 16"/>');
    $("tWifi").classList.toggle("on", !!w.ssid || !!w.wired);
    $("tWifiS").textContent = w.wired ? "Wired" : w.ssid || (w.on ? "Not connected" : "Off");
    const v = s.vol || {};
    if (v.pct != null) $("sVol").value = v.pct;
    $("icVol").innerHTML = svg(v.muted || !v.pct ? '<path d="M11 5L6 9H2v6h4l5 4zM22 9l-6 6M16 9l6 6"/>' : '<path d="M11 5L6 9H2v6h4l5 4zM15.5 8.5a5 5 0 0 1 0 7M19 5a10 10 0 0 1 0 14"/>');
    $("brRow").classList.toggle("hidden", s.bright == null); if (s.bright != null) $("sBr").value = s.bright;
    const b = s.battery;
    $("icBat").innerHTML = b ? `<span style="font-size:12px">${b.charging ? "⚡" : ""}${b.pct}%</span>` : "";
  } catch (_) {}
}

// ---------------- widgets ----------------
async function sys() {
  try {
    const s = await get("sys");
    const m = (l, v, txt) => `<div class="meter"><div class="l"><span>${l}</span><span>${txt}</span></div><div class="t"><i style="width:${v}%"></i></div></div>`;
    $("wSys").querySelector(".meters").innerHTML = m("CPU", s.cpu, s.cpu + "%") + m("Memory", s.mem, s.mem + "% of " + s.mem_total + " GB") + m("Disk", s.disk, s.disk_free + " GB free");
  } catch (_) {}
}
async function wx() {
  try {
    const w = await get("weather");
    if (!w.set) { $("wx").innerHTML = `<p>Add your city in Settings → Appearance to see the weather.</p>`; return; }
    if (w.error) { $("wx").innerHTML = `<p>${esc(w.error)}</p>`; return; }
    const day = (d) => new Date(d + "T12:00").toLocaleDateString([], { weekday: "short" });
    $("wx").innerHTML = `<div class="wxnow"><span class="i">${w.icon}</span><div><b>${w.temp}°</b><div style="color:var(--ink2);font-size:12px">${esc(w.desc)} · ${esc(w.city)}</div></div></div>
      <div class="wxd">${w.days.slice(1, 4).map((d) => `<div>${day(d.date)}<br>${d.icon}<br>${d.max}° / ${d.min}°</div>`).join("")}</div>`;
  } catch (_) {}
}
async function one() {
  try {
    const o = await get("one");
    $("oneDot").classList.toggle("on", o.up);
    $("oneText").textContent = o.up ? "Running. Ask it anything from the search bar, or open it from the dock." :
      o.installed ? "Installed but not running." : "Your AI that uses this computer for you. Not installed yet.";
    const b = $("oneBtn"); b.classList.toggle("hidden", o.up);
    b.textContent = o.installed ? "Start Tenketsu One" : "Install Tenketsu One";
    b.onclick = () => { if (o.installed) { const a = APPS.find((x) => x.id === "tenketsu-one"); if (a) launch(a); } else post("one/install").then(() => toast("Installing in a terminal window…")); };
  } catch (_) {}
}

// ---------------- events from the OS (Super key etc.) ----------------
async function events() {
  let since = 0;
  for (;;) {
    try {
      const r = await get("events?since=" + since);
      since = r.n;
      for (const ev of r.ev) {
        if (ev === "launcher") $("launcher").classList.contains("hidden") ? openLauncher() : closeAll();
        if (ev === "reload") location.reload();
        if (ev === "conf") { await loadConf(); wx(); }
      }
    } catch (_) { await new Promise((r) => setTimeout(r, 2000)); }
  }
}
async function loadConf() {
  CONF = await get("conf");
  document.documentElement.dataset.theme = CONF.theme;
  $("wall").dataset.w = CONF.wallpaper;
  document.documentElement.classList.toggle("taskbar", CONF.bar === "taskbar");
  $("wall").style.backgroundImage = CONF.wallpaper === "image" && CONF.wallpaper_file ? `url("/wall?p=${encodeURIComponent(CONF.wallpaper_file)}")` : "";
  const a = CONF.a11y || {};
  document.documentElement.classList.toggle("bigtext", !!a.bigtext);
  document.documentElement.classList.toggle("contrast", !!a.contrast);
  tick(); renderDock();
}

(async function init() {
  await loadConf();
  APPS = await get("apps");
  renderDock(); tick(); sys(); status(); one(); pollWins();
  setInterval(tick, 5000); setInterval(sys, 3000); setInterval(status, 10000); setInterval(one, 8000); wx(); setInterval(wx, 600000); setInterval(pollWins, 1000); setInterval(() => notifs(false), 5000);
  setInterval(async () => { APPS = await get("apps"); }, 60000);
  events();
})();

// ---------------- desktop right-click menu ----------------
const CTX = [["🖼 Change wallpaper", () => post("launch", { id: "tk-settings" })], ["🖥 Display settings", () => post("launch", { id: "tk-settings" })],
  ["⌨ Open terminal", () => post("launch", { cmd: "terminal" })], ["📁 Open Files", () => post("launch", { id: "tk-files" })],
  ["⇄ Switch dock / taskbar", () => post("conf", { bar: CONF.bar === "taskbar" ? "dock" : "taskbar" })], ["⚙ Settings", () => post("launch", { id: "tk-settings" })]];
document.addEventListener("contextmenu", (e) => {
  if (e.target.closest("#dock,#bar,.pop,#launcher,input")) return;
  e.preventDefault();
  const m = $("ctx");
  m.innerHTML = CTX.map(([t], i) => `<button data-c="${i}">${t}</button>`).join("");
  m.style.left = Math.min(e.clientX, innerWidth - 230) + "px"; m.style.top = Math.min(e.clientY, innerHeight - 260) + "px";
  closeAll(); m.classList.remove("hidden");
});
$("ctx").onclick = (e) => { const b = e.target.closest("[data-c]"); if (b) { CTX[+b.dataset.c][1](); $("ctx").classList.add("hidden"); } };
document.addEventListener("click", (e) => { if (!e.target.closest("#ctx")) $("ctx").classList.add("hidden"); });
