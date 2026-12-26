// The code editor: a folder tree, tabs, search, and care about files that Claude changes meanwhile.
import { useEffect, useRef, useState } from "preact/hooks";
import { closeSheet, confirmBox, cx, get, keep, L, openSheet, post, sleep, toast, touch, useMedia } from "../lib.js";
import { askClaude, Bar, Btn, Empty, Icon, IconBtn, menu, openApp, useArg, Wait } from "../parts.jsx";
import { FileIcon } from "./files.jsx";

let cm = null;
/** The editor itself is a separate download, fetched the first time a file is opened. */
export function loadEditor() {
  return (cm ||= new Promise((ok, no) => { if (window.WS_CM) return ok(window.WS_CM); const s = document.createElement("script"); s.src = "code.js"; s.onload = () => ok(window.WS_CM); s.onerror = () => { cm = null; no(new Error(L("The editor did not load", "المحرر ما فتح"))); }; document.head.append(s); }));
}
const nameOf = (f) => f.split("/").pop();
const KEYS = [["{ }", "{}", 1], ["( )", "()", 1], ["[ ]", "[]", 1], ["\" \"", "\"\"", 1], ["' '", "''", 1], ["` `", "``", 1], ["=", "="], [";", ";"], [":", ":"], ["/", "/"], ["<", "<"], [">", ">"], ["$", "$"], ["_", "_"], ["Tab", "  "]];

export function Code({ p, on, phone }) {
  const memo = "code." + p.name, start = useRef(null); if (!start.current) { try { start.current = JSON.parse(keep.get(memo, "")) || {}; } catch { start.current = {}; } }
  const [tabs, setTabs] = useState(start.current.tabs || (window.WS_DEMO ? window.WS_DEMO.open(p) : [])), [cur, setCur] = useState(start.current.cur || (window.WS_DEMO ? window.WS_DEMO.open(p)[0] : "")), [dirty, setDirty] = useState({}), [side, setSide] = useState(!phone), [clash, setClash] = useState(null), [ready, setReady] = useState(false), [wrap, setWrap] = useState(keep.get("wrap", phone ? "1" : "") === "1");
  const host = useRef(), docs = useRef(new Map()), box = useRef(), narrow = useRef(false), [slim, setSlim] = useState(phone);
  useEffect(() => { keep.set(memo, JSON.stringify({ tabs, cur })); }, [tabs, cur]);
  useEffect(() => { if (phone) return undefined; const ro = new ResizeObserver(([e]) => { const s = e.contentRect.width < 560; if (s !== narrow.current) { narrow.current = s; setSlim(s); setSide(!s); } }); ro.observe(box.current); return () => ro.disconnect(); }, []);
  useArg("code", (a) => a.file && open(a.file.startsWith("/") ? a.file : p.path + "/" + a.file, a.line));

  function open(f, line) { setTabs((t) => (t.includes(f) ? t : [...t, f])); setCur(f); const d = docs.current.get(f); if (line) { if (d?.ed) setTimeout(() => d.ed.line(line), 60); else docs.current.set(f, { ...d, line }); } if (slim) setSide(false); closeSheet(); }
  async function shut(f) {
    if (dirty[f] && !(await confirmBox({ title: L("Close without saving?", "تسكّره بدون حفظ؟"), text: nameOf(f), yes: L("Close it", "سكّره"), danger: true }))) return;
    docs.current.get(f)?.ed?.destroy(); docs.current.get(f)?.el?.remove(); docs.current.delete(f); const t = tabs.filter((x) => x !== f); setTabs(t); setDirty((d) => ({ ...d, [f]: false })); if (cur === f) setCur(t[Math.max(0, tabs.indexOf(f) - 1)] || "");
  }
  async function save(f = cur, force) {
    const d = docs.current.get(f); if (!d?.ed || d.busy) return; d.busy = true; const text = d.ed.text();
    try { const r = await post("/api/fs/write", { path: f, text, v: force ? "" : d.v }); d.v = r.v; d.text = text; setDirty((x) => ({ ...x, [f]: d.ed.text() !== text })); setClash(null); toast(L("Saved", "انحفظ")); } catch (e) { if (e.status === 409) setClash({ f, v: e.data.v }); else toast(e.message, true); }
    d.busy = false;
  }
  // show the current file, creating its editor the first time
  useEffect(() => {
    let live = true; setClash(null);
    for (const [f, d] of docs.current) if (d.el) d.el.hidden = f !== cur;
    if (!cur) return undefined;
    const had = docs.current.get(cur); if (had?.ed) { setReady(true); return undefined; }
    setReady(false);
    (async () => {
      try {
        const [C, r] = await Promise.all([loadEditor(), get("/api/fs/read", { path: cur })]); if (!live || docs.current.get(cur)?.ed) return;
        if (r.bin) { toast(L("Not a text file", "مش ملف نصي"), true); shut(cur); return; }
        const el = document.createElement("div"); el.className = "ed"; host.current.append(el); const d = { ...docs.current.get(cur), el, v: r.v, text: r.text }, f = cur;
        d.ed = C.create(el, { text: r.text, name: f, wrap, save: () => save(f), change: (doc) => { const x = doc.length !== d.text.length || doc.toString() !== d.text; setDirty((o) => (!!o[f] === x ? o : { ...o, [f]: x })); } });
        docs.current.set(f, d); if (d.line) d.ed.line(d.line); setReady(true);
      } catch (e) { if (live) { toast(e.message, true); setTabs((t) => t.filter((x) => x !== cur)); setCur(""); } }
    })();
    return () => { live = false; };
  }, [cur]);
  useEffect(() => () => { for (const d of docs.current.values()) d.ed?.destroy(); }, []);
  // Claude may be editing the same file
  useEffect(() => {
    if (!on || !cur) return undefined;
    const id = setInterval(async () => {
      const d = docs.current.get(cur); if (!d?.ed || d.busy || document.hidden) return;
      try { const r = await get("/api/fs/read", { path: cur, v: d.v }); if (r.same || r.v === d.v || d.busy) return; if (d.ed.text() === d.text) { d.v = r.v; d.text = r.text; d.ed.set(r.text); } else setClash({ f: cur, v: r.v, text: r.text }); } catch { /* deleted or offline: saving says so */ }
    }, 3000);
    return () => clearInterval(id);
  }, [on, cur]);
  const theirs = async () => { const r = await get("/api/fs/read", { path: cur }), d = docs.current.get(cur); d.v = r.v; d.text = r.text; d.ed.set(r.text); setClash(null); };
  const ed = () => docs.current.get(cur)?.ed, rel = (f) => (f.startsWith(p.path + "/") ? f.slice(p.path.length + 1) : f);
  const ask = () => { const s = ed()?.picked(); askClaude(s ? L(`In ${rel(cur)}, lines ${s.from}-${s.to}: `, `بملف ${rel(cur)}، الأسطر ${s.from}-${s.to}: `) : L(`In ${rel(cur)}: `, `بملف ${rel(cur)}: `)); };
  const finder = (all) => openSheet({ title: all ? L("Search in files", "بحث جوّا الملفات") : L("Go to file", "افتح ملف"), wide: true, body: <Finder p={p} all={all} pick={open} /> });
  const more = () => menu(cur ? nameOf(cur) : L("Code", "الكود"), [
    { t: L("Go to file", "افتح ملف"), d: touch() ? "" : "Ctrl P", icon: "file-magnifying-glass", go: () => finder(false) }, { t: L("Search in files", "بحث جوّا الملفات"), d: touch() ? "" : "Ctrl Shift F", icon: "magnifying-glass", go: () => finder(true) },
    cur && { t: L("Find in this file", "دوّر بهالملف"), d: touch() ? "" : "Ctrl F", icon: "text-aa", go: () => ed()?.find() }, cur && { t: L("Ask Claude about this", "اسأل Claude عنه"), icon: "chat-circle-dots", go: ask },
    { t: wrap ? L("Do not wrap long lines", "لا تلف الأسطر الطويلة") : L("Wrap long lines", "لف الأسطر الطويلة"), icon: "text-align-left", go: () => { setWrap(!wrap); keep.set("wrap", wrap ? "0" : "1"); for (const d of docs.current.values()) d.ed?.wrap(!wrap); } }]);
  useEffect(() => { if (!on || phone) return undefined; const k = (e) => { if (!(e.ctrlKey || e.metaKey)) return; const c = e.key.toLowerCase(); if (c === "p" && !e.shiftKey) { e.preventDefault(); finder(false); } if (c === "f" && e.shiftKey) { e.preventDefault(); finder(true); } }; box.current.addEventListener("keydown", k); return () => box.current?.removeEventListener("keydown", k); }, [on]);
  return (
    <div class={cx("code", slim && "slim")} ref={box} tabIndex="-1">
      <Bar title="" end={<>{cur && <Btn kind={dirty[cur] ? "main" : ""} disabled={!dirty[cur]} class="small" onClick={() => save()}>{L("Save", "احفظ")}</Btn>}<IconBtn icon="dots-three" label={L("More", "خيارات")} onClick={more} /></>}><IconBtn icon={phone ? "tree-view" : "sidebar-simple"} label={L("Files", "الملفات")} aria-pressed={side} onClick={() => setSide(!side)} />
        <div class="tabs files">{tabs.map((f) => <span key={f} class={cx(f === cur && "on")}><button type="button" aria-pressed={f === cur} onClick={() => setCur(f)} title={rel(f)}><bdi>{nameOf(f)}</bdi>{dirty[f] && <i class="dot" />}</button>{f === cur && <button type="button" class="tx" aria-label={L("Close ", "سكّر ") + nameOf(f)} onClick={() => shut(f)}><Icon n="x" size={13} /></button>}</span>)}</div></Bar>
      <div class="split">
        {side && <aside class="tree"><Tree p={p} path={p.path} open={open} cur={cur} root /></aside>}
        <div class="edit">
          {clash && <div class="clash"><Icon n="warning-circle" fill size={18} /><p>{L("This file changed on the server while you were editing.", "الملف تغيّر على السيرفر وإنت بتعدّل عليه.")}</p><Btn class="small" onClick={async () => { const r = await get("/api/fs/read", { path: cur }); openSheet({ title: nameOf(cur), wide: true, body: <Compare a={r.text} b={ed().text()} name={cur} /> }); }}>{L("Compare", "قارن")}</Btn><Btn class="small" onClick={theirs}>{L("Take theirs", "خذ الجديد")}</Btn><Btn class="small" onClick={() => save(cur, true)}>{L("Keep mine", "خلّي نسختي")}</Btn></div>}
          <div class="host" dir="ltr" ref={host} />
          {!cur ? <Empty icon="brackets-curly" title={L("Open a file", "افتح ملف")} action={<Btn icon="file-magnifying-glass" onClick={() => finder(false)}>{L("Go to file", "دوّر على ملف")}</Btn>}>{L("Pick one from the list, or search by name.", "اختار واحد من القائمة، أو دوّر بالاسم.")}</Empty> : !ready && <Wait />}
          {cur && touch() && <div class="keys sym" role="toolbar" dir="ltr" onPointerDown={(e) => e.preventDefault()}><button type="button" onClick={() => ed()?.undo()} aria-label={L("Undo", "تراجع")}><Icon n="arrow-counter-clockwise" size={17} /></button><button type="button" onClick={() => ed()?.redo()} aria-label={L("Redo", "أعد")}><Icon n="arrow-clockwise" size={17} /></button>{KEYS.map(([t, x, b]) => <button type="button" key={t} onClick={() => ed()?.insert(x, b)}>{t}</button>)}</div>}
        </div>
      </div>
    </div>
  );
}
function Compare({ a, b, name }) { const r = useRef(); useEffect(() => { let v; loadEditor().then((C) => { v = C.compare(r.current, a, b, name); }); return () => v?.destroy(); }, []); return <>{innerWidth < 700 ? <p class="say">{L("Green is yours, red is what the server has.", "الأخضر نسختك، والأحمر اللي على السيرفر.")}</p> : <div class="cmphead"><span>{L("On the server", "على السيرفر")}</span><span>{L("Yours", "نسختك")}</span></div>}<div class="cmp" ref={r} dir="ltr" /></>; }

function Tree({ p, path, open, cur, depth = 0 }) {
  const [list, setList] = useState(null), [up, setUp] = useState(() => new Set(cur?.startsWith(path + "/") ? [cur.slice(path.length + 1).split("/")[0]] : []));
  const load = () => get("/api/fs/list", { path }).then((r) => setList(r.items), () => setList([]));
  useEffect(() => { load(); const id = setInterval(() => !document.hidden && load(), 8000); return () => clearInterval(id); }, [path]);
  if (!list) return depth ? null : <Wait />;
  return <ul>{list.filter((f) => !(f.d && /^(\.git|node_modules|\.ws-uploads|vendor)$/.test(f.n))).map((f) => { const full = path + "/" + f.n, isUp = up.has(f.n); return <li key={f.n}><button type="button" style={{ paddingInlineStart: 12 + depth * 14 + "px" }} class={cx(full === cur && "cur", f.g && "g" + f.g)} aria-expanded={f.d ? isUp : undefined} onClick={() => { if (f.d) setUp((s) => { const n = new Set(s); n.has(f.n) ? n.delete(f.n) : n.add(f.n); return n; }); else open(full); }}>{f.d ? <Icon n={isUp ? "caret-down" : "caret-right"} flip={!isUp} size={12} /> : <FileIcon n={f.n} size={16} />}<bdi>{f.n}</bdi></button>{f.d && isUp && <Tree p={p} path={full} open={open} cur={cur} depth={depth + 1} />}</li>; })}</ul>;
}
function Finder({ p, all, pick }) {
  const [q, setQ] = useState(""), [hits, setHits] = useState(null), ref = useRef(), [at, setAt] = useState(0);
  useEffect(() => { ref.current?.focus(); }, []);
  useEffect(() => { let live = true; if (all && q.length < 2) { setHits(null); return undefined; } const id = setTimeout(() => get(all ? "/api/fs/grep" : "/api/fs/find", { path: p.path, q }).then((r) => live && (setHits(r.hits), setAt(0)), (e) => toast(e.message, true)), all ? 260 : 90); return () => { live = false; clearTimeout(id); }; }, [q]);
  const go = (h) => h && pick(p.path + "/" + h.f, h.l);
  return <div class="finder"><label class="search"><Icon n="magnifying-glass" size={18} /><input ref={ref} type="search" dir="auto" value={q} onInput={(e) => setQ(e.currentTarget.value)} onKeyDown={(e) => { if (e.key === "Enter") go(hits?.[at]); if (e.key === "ArrowDown") { e.preventDefault(); setAt(Math.min((hits?.length || 1) - 1, at + 1)); } if (e.key === "ArrowUp") { e.preventDefault(); setAt(Math.max(0, at - 1)); } }} placeholder={all ? L("Text to find", "النص اللي بتدوّر عليه") : L("File name", "اسم الملف")} aria-label={L("Search", "بحث")} autocapitalize="off" spellcheck={false} /></label>
    {hits && <ul class="hits" dir="ltr">{hits.map((h, i) => <li key={h.f + (h.l || "")}><button type="button" aria-current={i === at} onClick={() => go(h)}><FileIcon n={h.f} size={17} /><span><b>{h.f.split("/").pop()}{h.l && <em>:{h.l}</em>}</b><small>{h.t ? <code>{h.t}</code> : h.f.split("/").slice(0, -1).join("/")}</small></span></button></li>)}{!hits.length && <li class="say">{L("Nothing found.", "ما لقيت إشي.")}</li>}</ul>}</div>;
}
