// Talking to the server, the shared state, two languages, and small helpers.
import { useEffect, useRef, useState } from "preact/hooks";
import { chosenLang, firstLang } from "./lang.js";
import { sessions } from "./session.js";

// ---- choices kept in this browser
export const keep = {
  get(k, d) { try { const v = localStorage.getItem("ws." + k); return v === null ? d : v; } catch { return d; } },
  set(k, v) { try { v === "" || v == null ? localStorage.removeItem("ws." + k) : localStorage.setItem("ws." + k, v); } catch { /* private mode */ } },
};
// ---- languages: L("Push", "ادفع") picks the one in use
const root = document.documentElement;
function showLang(x) { root.lang = x; root.dir = x === "ar" ? "rtl" : "ltr"; }
/** A choice of the person, kept in this browser. */
export function setLang(x) { keep.set("language", x); showLang(x); }
// not kept: until somebody chooses, the page goes on following the browser
showLang(firstLang(chosenLang(keep.get("language", ""), keep.get("lang", "")), navigator.languages));
export const ar = () => root.lang === "ar";
export const L = (en, a) => (root.lang === "ar" ? a : en);
// ---- light, dark, or like the device
export const themeNow = () => root.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
export function setTheme(t) {
  keep.set("theme", t); if (t) root.dataset.theme = t; else delete root.dataset.theme;
  document.querySelectorAll('meta[name="theme-color"]').forEach((m) => { m.content = t ? (t === "dark" ? "#141518" : "#ffffff") : /dark/.test(m.media) ? "#141518" : "#ffffff"; }); // the phone's own top bar follows
}
setTheme(keep.get("theme", root.dataset.theme || ""));

export class ApiError extends Error {}
async function request(method, path, query, body, raw) {
  if (window.WS_DEMO) return window.WS_DEMO(method, path, query || {}, body, raw);
  const opt = { method, headers: { "X-WS": "1", "X-Lang": root.lang }, credentials: "same-origin" };
  if (raw) opt.body = raw;
  else if (body) { opt.body = JSON.stringify(body); opt.headers["Content-Type"] = "application/json"; }
  let r;
  try { r = await fetch(path + (query ? "?" + new URLSearchParams(query) : ""), opt); } catch { const e = new ApiError(L("No connection to the server", "ما في اتصال بالسيرفر")); e.offline = true; throw e; }
  const d = await r.json().catch(() => ({}));
  if (r.status === 401) { session.lost(); const e = new ApiError(L("Sign in", "سجّل دخول")); e.status = 401; throw e; }
  if (!r.ok) { const e = new ApiError(d.error || L("Something went wrong", "صار خطأ") + " (" + r.status + ")"); e.data = d; e.status = r.status; throw e; }
  return d;
}
export const get = (path, query) => request("GET", path, query);
export const post = (path, body) => request("POST", path, null, body || {});
export const upload = (query, file) => request("POST", "/api/upload", query, null, file);

// ---- shared state
export const store = {
  s: { auth: null, out: false, data: null, sys: null, h: "", offline: false, toasts: [], sheet: null, pop: null, route: parseRoute(), args: {} },
  subs: new Set(),
  set(patch) { store.s = { ...store.s, ...patch }; store.subs.forEach((f) => f()); },
};
export function useStore() {
  const [, tick] = useState(0);
  useEffect(() => { const f = () => tick((n) => n + 1); store.subs.add(f); return () => store.subs.delete(f); }, []);
  return store.s;
}
export const session = sessions(keep, store);
let pending = null;
export function refresh() {
  if (pending?.counts()) return pending.done; // one from before a sign-out is not waited for
  const counts = session.asking(), mine = { counts };
  mine.done = get("/api/state", store.s.h ? { h: store.s.h } : null).then((r) => {
    if (!counts()) return;
    session.seen();
    store.set({ auth: true, out: false, offline: false, sys: r.sys, ...(r.data ? { data: r.data, h: r.h } : {}) });
  }).catch((e) => { if (e.offline) store.set({ offline: true }); }).finally(() => { if (pending === mine) pending = null; });
  pending = mine;
  return mine.done;
}

// ---- where we are: #/<project>/<app>, or #//<app> for what belongs to every project
export function parseRoute() {
  const [p = "", app = ""] = location.hash.replace(/^#\/?/, "").split("/").map(decodeURIComponent);
  return { p, app };
}
export const link = (p, app) => "#/" + encodeURIComponent(p || "") + (app ? "/" + encodeURIComponent(app) : "");
export function go(p, app) { location.hash = link(p, app); }
// leaving the screen closes a sheet as its X does
window.addEventListener("hashchange", () => { store.s.sheet?.done?.(false); store.set({ route: parseRoute(), sheet: null, pop: null }); });

// ---- messages and dialogs
let tid = 0;
export function toast(text, bad) {
  const t = { id: ++tid, text, bad };
  store.set({ toasts: [...store.s.toasts.slice(-2), t] });
  setTimeout(() => store.set({ toasts: store.s.toasts.filter((x) => x !== t) }), bad ? 6000 : 2400);
}
export const openSheet = (sheet) => store.set({ sheet, pop: null });
export const closeSheet = () => store.set({ sheet: null });
export const confirmBox = (o) => new Promise((done) => openSheet({ ...o, confirm: true, done }));

// ---- actions
export async function act(op, params, okText) {
  try { const r = await post("/api/do", { op, ...params }); if (okText) toast(okText); refresh(); return r; } catch (e) { toast(e.message, true); return null; }
}
/** A long action whose output shows up as it arrives. */
export function useJob() {
  const [job, setJob] = useState(null), alive = useRef(true);
  useEffect(() => () => { alive.current = false; }, []);
  async function run(op, params) {
    const show = (j) => alive.current && setJob(j);
    show({ op, out: [], done: false });
    try {
      const { job: id } = await post("/api/do", { op, ...params });
      for (;;) { const r = await get("/api/job", { id }); show({ op, ...r }); if (r.done) { refresh(); return r; } await sleep(450); }
    } catch (e) { const r = { op, out: [e.message], done: true, ok: false }; show(r); return r; }
  }
  return { job, run, busy: !!job && !job.done, clear: () => setJob(null) };
}
/** Load something once, again when `deps` change, and on demand. */
export function useLoad(path, query, deps = []) {
  const [st, set] = useState({ data: null, error: "" });
  const load = (extra) => get(path, { ...query, ...extra }).then((data) => { set({ data, error: "" }); return data; }, (e) => { set((o) => ({ data: o.data, error: e.message })); });
  useEffect(() => { set((o) => ({ ...o, error: "" })); load(); }, deps);
  return { ...st, load };
}
/** Numbers for the charts, with days as this device counts them. */
export const useStats = () => useLoad("/api/stats", { tz: -new Date().getTimezoneOffset() });
/** Resolves when the page is on screen: at once if it already is. */
export const shown = () => new Promise((done) => {
  const look = () => { if (document.hidden) return; document.removeEventListener("visibilitychange", look); done(); };
  document.addEventListener("visibilitychange", look);
  look();
});
/** Run fn over and over while the page is visible. fn returns how long to wait before the next round. */
export function useLoop(fn, deps) {
  useEffect(() => {
    let on = true, wake = null;
    const seen = () => { if (!document.hidden && wake) wake(); };
    document.addEventListener("visibilitychange", seen);
    (async () => {
      while (on) {
        if (document.hidden) { await new Promise((r) => { wake = r; }); wake = null; continue; }
        let ms = 1000;
        try { ms = await fn(() => on); } catch (e) { ms = e.offline ? 2500 : 1500; }
        if (on && ms) await sleep(ms);
      }
    })();
    return () => { on = false; if (wake) wake(); document.removeEventListener("visibilitychange", seen); };
  }, deps);
}
export function useMedia(q) {
  const [m, set] = useState(() => matchMedia(q).matches);
  useEffect(() => { const l = matchMedia(q), f = () => set(l.matches); f(); l.addEventListener("change", f); return () => l.removeEventListener("change", f); }, [q]);
  return m;
}

// ---- words and numbers
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
export const cx = (...a) => a.filter(Boolean).join(" ");
export const touch = () => matchMedia("(pointer: coarse)").matches;
const WORDS = {
  task: ["task", "tasks", "مهمة وحدة", "مهمتين", "مهام", "مهمة"], change: ["change", "changes", "تغيير واحد", "تغييرين", "تغييرات", "تغيير"], step: ["step", "steps", "خطوة وحدة", "خطوتين", "خطوات", "خطوة"],
  min: ["min", "min", "دقيقة", "دقيقتين", "دقايق", "دقيقة"], hour: ["hour", "hours", "ساعة", "ساعتين", "ساعات", "ساعة"], day: ["day", "days", "يوم", "يومين", "أيام", "يوم"], file: ["file", "files", "ملف واحد", "ملفين", "ملفات", "ملف"],
};
export function count(n, w) {
  const [one, many, a1, a2, a3, a11] = WORDS[w];
  return ar() ? (n === 1 ? a1 : n === 2 ? a2 : n >= 3 && n <= 10 ? n + " " + a3 : n + " " + a11) : n + " " + (n === 1 ? one : many);
}
export const span = (sec) => (sec < 3600 ? count(Math.max(1, Math.round(sec / 60)), "min") : sec < 86400 ? count(Math.round(sec / 3600), "hour") : count(Math.round(sec / 86400), "day"));
export function ago(t) {
  const sec = Date.now() / 1000 - (typeof t === "string" ? Date.parse(t) / 1000 : +t);
  return !isFinite(sec) ? "" : sec < 50 ? L("just now", "هلأ") : L(span(sec) + " ago", "قبل " + span(sec));
}
export const clock = (t) => new Date(t * 1000).toLocaleTimeString(L("en-GB", "ar-u-nu-latn"), { hour: "numeric", minute: "2-digit" });
export const day = (t) => new Date(t * 1000).toLocaleDateString(L("en-GB", "ar-u-nu-latn"), { day: "numeric", month: "short" });
// A phone keeps separate cookies for its browser and for the app on the home screen: a sign-in says which it is.
export const homeApp = () => matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
/** Keep "3.4 GB" together, left-to-right, inside an Arabic sentence. */
export const ltr = (s) => "\u2066" + s + "\u2069";
export const bytes = (b) => ltr(b < 1000 ? b + " B" : b < 1e6 ? (b / 1024).toFixed(b < 1e4 ? 1 : 0) + " KB" : b < 1e9 ? (b / 2 ** 20).toFixed(1) + " MB" : (b / 2 ** 30).toFixed(1) + " GB");
export const mb = (m) => ltr(m >= 1000 ? (m / 1024).toFixed(1) + " GB" : m + " MB");
export const used = (free, total) => (total ? Math.round(100 - (100 * free) / total) : 0);
export const titleOf = (p) => p.title || p.name;
export const project = (n) => store.s.data?.projects.find((p) => p.name === n);

export const STATES = {
  ask: [() => L("Needs you", "بده جوابك"), "need"], retry: [() => L("Keeps stopping", "عم يوقف"), "bad"], down: [() => L("Stopped", "واقف"), "bad"],
  busy: [() => L("Working", "عم يشتغل"), "run"], boot: [() => L("Starting", "عم يفتح"), "mute"], idle: [() => L("Ready", "جاهز"), "ok"], on: [() => L("Open", "مفتوح"), "ok"],
  app: [() => L("In the Claude app", "بتطبيق Claude"), "ok"], off: [() => L("Off", "مطفي"), "mute"],
};
export const STAGES = { plan: () => L("Planning", "تخطيط"), dev: () => L("Building", "تطوير"), live: () => L("Live", "مباشر"), hold: () => L("On hold", "مجمّد") };
export const acctName = (a) => (a === "default" ? L("Main", "الأساسي") : a);

/** Direction by what most of the text is: an Arabic sentence that opens with a Latin name is still right-to-left. */
export function dirOf(t) {
  const s = String(t).replace(/`[^`]*`|https?:\S+/g, ""), a = (s.match(/[\u0600-\u06ff]/g) || []).length, la = (s.match(/[A-Za-z]/g) || []).length;
  return a ? (a * 2.5 >= la ? "rtl" : "ltr") : la ? "ltr" : undefined;
}
/** Markdown as plain words, for a preview line. */
export const plain = (t) => t.replace(/^---[\s\S]*?---\s*/, "").replace(/\[([^\]]+)\]\([^)]*\)/g, "$1").replace(/^\s*(#{1,6}|>|[-*+]|\d+\.)\s+/gm, "").replace(/\*\*|__|`/g, "").trim();
export async function copy(text) {
  try { await navigator.clipboard.writeText(text); toast(L("Copied", "انتسخ")); } catch {
    const t = document.createElement("textarea"); t.value = text; document.body.append(t); t.select();
    const ok = document.execCommand("copy"); t.remove(); toast(ok ? L("Copied", "انتسخ") : L("Could not copy", "ما قدرت أنسخ"), !ok);
  }
}
/** Photos from a phone are large (or HEIC). Make them a JPEG that uploads fast. */
export async function shrink(file) {
  const fine = /^image\/(png|jpeg|webp|gif)$/.test(file.type);
  if (!/^image\//.test(file.type) || (fine && file.size < 1.5e6)) return { blob: file, name: file.name || "image.png" };
  try {
    let img;
    try { img = await createImageBitmap(file); } catch { img = new Image(); img.src = URL.createObjectURL(file); await img.decode(); }
    const k = Math.min(1, 2200 / Math.max(img.width, img.height)), c = document.createElement("canvas");
    c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
    c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
    return { blob: await new Promise((r) => c.toBlob(r, "image/jpeg", 0.86)), name: (file.name || "photo").replace(/\.\w+$/, "") + ".jpg" };
  } catch { return { blob: file, name: file.name || "image" }; }
}
