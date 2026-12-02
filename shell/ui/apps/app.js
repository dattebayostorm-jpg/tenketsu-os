// shared helpers for built-in Tenketsu apps (opened by tk-app with the token in the URL hash)
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const TK = (location.hash.match(/t=([0-9a-f]+)/) || [])[1] || sessionStorage.getItem("tk") || "";
if (TK) { sessionStorage.setItem("tk", TK); history.replaceState(null, "", location.pathname); }
function api(p, body) {
  const o = { headers: { "X-TK": TK, "Content-Type": "application/json" } };
  if (body) { o.method = "POST"; o.body = JSON.stringify(body); }
  return fetch("/api/" + p, o).then((r) => r.json());
}
api("conf").then((c) => {
  document.documentElement.dataset.theme = c.theme;
  const a = c.a11y || {};
  document.documentElement.classList.toggle("bigtext", !!a.bigtext);
  document.documentElement.classList.toggle("contrast", !!a.contrast);
}).catch(() => {});
