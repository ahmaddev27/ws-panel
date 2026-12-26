// Moving around: the side list and panes on a computer, one screen at a time on a phone.
import { useEffect, useRef, useState } from "preact/hooks";
import { act, ago, closeSheet, count, cx, dirOf, get, go, keep, L, link, openSheet, post, project, STAGES, store, titleOf, toast, used, useLoop, useStats, useStore } from "./lib.js";
import { AppIcon, appName, APPS, Badge, Btn, Empty, Icon, IconBtn, MAIN, menu, MINE, openApp, Pane, SHARED, State, upProject, useMedia, Wait } from "./parts.jsx";
import { AskCard, byState, needs } from "./apps/overview.jsx";
import { openNew } from "./apps/newproject.jsx";
import { openLooks } from "./apps/settings.jsx";
import { GLOBAL, SCREENS } from "./apps/index.jsx";

const bad = (d, k) => d.problems.some((x) => k.test(x.kind));
/** What a line in the list says about its app. */
function hint(a, p, d, sys) {
  if (a === "claude") return p.state === "ask" ? <i class="dot need" /> : p.state === "busy" ? <i class="dot run" /> : p.state === "retry" ? <i class="dot bad" /> : null;
  if (a === "git") return p.git.dirty + p.git.ahead + p.git.behind || null;
  if (a === "tasks") return p.tasks.filter((t) => !t.done).length || null;
  if (a === "ci") return p.runner === "busy" ? <i class="dot run" /> : null;
  if (a === "servers") return bad(d, /server/) ? <i class="dot bad" /> : null;
  if (a === "monitor") return bad(d, /site|cert|disk/) ? <i class="dot bad" /> : sys ? used(sys.mem_free, sys.mem_total) + "%" : null;
  return null;
}
export function openSwitcher() {
  const d = store.s.data, list = d.projects.filter((p) => !p.hidden).sort(byState);
  openSheet({ title: L("Projects", "المشاريع"), body: <><ul class="rowsl">{list.map((p) => <li key={p.name}><a href={link(p.name)} aria-current={p.name === store.s.route.p ? "page" : undefined} onClick={closeSheet}><Badge p={p} size={40} /><span><b dir="auto">{titleOf(p)}</b><small dir="auto">{p.client || STAGES[p.stage]?.()}</small></span><State s={p.state} /></a></li>)}</ul><footer><Btn icon="squares-four" onClick={() => { closeSheet(); go(""); }}>{appName("overview")}</Btn><Btn icon="plus" onClick={openNew}>{L("New project", "مشروع جديد")}</Btn></footer></> });
}

// ------------------------------------------------------------ on a computer
function Side({ p, shown, app }) {
  const { data, sys } = useStore(), n = needs(data).length, list = data.projects.filter((x) => !x.hidden).sort(byState);
  const Row = ({ a, on, value, onClick }) => <li><button type="button" class={cx("srow", on && "on")} aria-current={on ? "page" : undefined} onClick={onClick || (() => openApp(a))}><AppIcon id={a} size={18} /><span>{appName(a)}</span><em>{value}</em></button></li>;
  return (
    <aside class="side">
      <ul><Row a="overview" on={!p && !app} value={n > 0 && <b class="n">{n}</b>} onClick={() => go("")} />{!p && <><Row a="projects" on={app === "projects"} onClick={() => go("", "projects")} /><Row a="tasks" on={app === "tasks"} value={data.projects.reduce((s, x) => s + x.tasks.filter((t) => !t.done).length, 0) || null} onClick={() => go("", "tasks")} /></>}</ul>
      {p ? <><button type="button" class="pname" onClick={openSwitcher}><b dir="auto">{titleOf(p)}</b><Icon n="caret-up-down" size={16} /></button><ul>{MINE.slice(0, 5).map((a) => <Row key={a} a={a} on={shown.includes(a)} value={hint(a, p, data, sys)} />)}</ul><ul>{MINE.slice(5).map((a) => <Row key={a} a={a} on={shown.includes(a)} value={hint(a, p, data, sys)} />)}</ul></>
        : <><div class="shead"><span>{L("Projects", "المشاريع")}</span><IconBtn icon="plus" size={16} label={L("New project", "مشروع جديد")} onClick={openNew} /></div><ul class="grow">{list.map((x) => <li key={x.name}><a class="srow" href={link(x.name)}><i class={cx("dot", { ask: "need", busy: "run", retry: "bad", down: "bad", off: "off" }[x.state] || "ok")} /><span dir="auto">{titleOf(x)}</span></a></li>)}</ul></>}
      <span class="fill" />
      <ul>{SHARED.map((a) => <Row key={a} a={a} on={shown.includes(a) || (!p && app === a)} value={hint(a, p || {}, data, sys)} onClick={() => (p ? openApp(a) : go("", a))} />)}</ul>
    </aside>
  );
}
const SLOT = { claude: "l", tasks: "l", git: "l", ci: "l", memory: "l", info: "l", code: "r", files: "r", chrome: "r", store: "r", servers: "r", monitor: "r", settings: "r", term: "b" };
const START = () => ({ l: ["claude"], r: ["code"], b: ["term"], cur: { l: "claude", r: "code", b: "term" }, lw: 0.37, bh: 0.3, big: "" });
/** The panes as they were left, from this browser or from another device. Anything unknown is dropped. */
function readDesk(p) {
  let d = p.desk; try { d = JSON.parse(keep.get("desk." + p.name, "")) || d; } catch { /* first time in this browser */ }
  if (!d?.cur) return START();
  const n = { ...START(), lw: +d.lw || 0.37, bh: +d.bh || 0.3, big: "", cur: {} };
  for (const s of ["l", "r", "b"]) { n[s] = (Array.isArray(d[s]) ? d[s] : []).filter((a) => SCREENS[a]); n.cur[s] = n[s].includes(d.cur[s]) ? d.cur[s] : n[s][0] || ""; }
  return n;
}

function Desk({ p, d, setD }) {
  const area = useRef(), [drag, setDrag] = useState(null), slots = ["l", "r", "b"].filter((s) => d[s].length);
  const at = (e) => { const a = area.current.getBoundingClientRect(), rtl = document.documentElement.dir === "rtl", x = rtl ? (a.right - e.clientX) / a.width : (e.clientX - a.left) / a.width, y = (e.clientY - a.top) / a.height; return x < (d.l.length ? d.lw : 0.3) ? "l" : y > 1 - (d.b.length ? d.bh : 0.3) ? "b" : "r"; };
  function grab(e, app) {
    if (e.button || e.pointerType === "touch") return; const x0 = e.clientX, y0 = e.clientY; let on = false;
    const move = (ev) => { if (!on && Math.abs(ev.clientX - x0) + Math.abs(ev.clientY - y0) < 9) return; on = true; setDrag(at(ev)); }, up = (ev) => { removeEventListener("pointermove", move); removeEventListener("pointerup", up); setDrag(null); if (on) place(app, at(ev)); };
    addEventListener("pointermove", move); addEventListener("pointerup", up);
  }
  const place = (app, to) => setD((o) => { const n = { ...o, cur: { ...o.cur }, big: "" }; for (const s of ["l", "r", "b"]) if (s !== to && n[s].includes(app)) { n[s] = n[s].filter((a) => a !== app); if (n.cur[s] === app) n.cur[s] = n[s][0] || ""; } if (!n[to].includes(app)) n[to] = [...n[to], app]; n.cur[to] = app; return n; });
  const shut = (s) => setD((o) => { const app = o.cur[s], i = o[s].indexOf(app), l = o[s].filter((a) => a !== app); return { ...o, [s]: l, cur: { ...o.cur, [s]: l[Math.max(0, i - 1)] || "" }, big: o.big === s && !l.length ? "" : o.big }; });
  function split(e, k) {
    e.preventDefault(); const a = area.current.getBoundingClientRect(), rtl = document.documentElement.dir === "rtl"; document.body.classList.add("dragging");
    const move = (ev) => setD((o) => (k === "lw" ? { ...o, lw: Math.max(0.2, Math.min(0.75, (rtl ? a.right - ev.clientX : ev.clientX - a.left) / a.width)) } : { ...o, bh: Math.max(0.14, Math.min(0.8, (a.bottom - ev.clientY) / a.height)) })), up = () => { removeEventListener("pointermove", move); removeEventListener("pointerup", up); document.body.classList.remove("dragging"); };
    addEventListener("pointermove", move); addEventListener("pointerup", up);
  }
  const pane = (s) => <section key={s} class={cx("pane", d.big && d.big !== s && "away")} style={s === "l" ? { width: slots.length > 1 && !d.big ? d.lw * 100 + "%" : "100%" } : s === "b" && d.r.length && !d.big ? { height: d.bh * 100 + "%", flex: "none" } : { flex: 1 }}>
    <Pane.Provider value={{ tabs: d[s], cur: d.cur[s], show: (a) => setD((o) => ({ ...o, cur: { ...o.cur, [s]: a } })), close: () => shut(s), big: d.big === s, grow: () => setD((o) => ({ ...o, big: o.big === s ? "" : s })), grab }}>{d[s].map((a) => { const S = SCREENS[a]; return <div key={p.name + a} class="app" hidden={a !== d.cur[s]}><S p={p} on={a === d.cur[s]} /></div>; })}</Pane.Provider></section>;
  if (!slots.length) return <div class="desk"><div class="pane"><div class="scroll"><ProjectHome p={p} /></div></div></div>;
  const right = d.r.length || d.b.length;
  return <div class="desk" ref={area}>{d.l.length > 0 && pane("l")}{d.l.length > 0 && right > 0 && !d.big && <i class="vsplit" onPointerDown={(e) => split(e, "lw")} />}{right > 0 && <div class={cx("rcol", d.big === "l" && "away")}>{d.r.length > 0 && pane("r")}{d.r.length > 0 && d.b.length > 0 && !d.big && <i class="hsplit" onPointerDown={(e) => split(e, "bh")} />}{d.b.length > 0 && pane("b")}</div>}{drag && <div class={"drop " + drag} style={drag === "l" ? { width: (d.l.length ? d.lw : 0.3) * 100 + "%" } : { insetInlineStart: (d.l.length ? d.lw : 0.3) * 100 + "%", ...(drag === "b" ? { top: (1 - (d.b.length ? d.bh : 0.3)) * 100 + "%" } : { bottom: (d.b.length ? d.bh : 0.3) * 100 + "%" }) }} />}</div>;
}
function Wide({ p, app }) {
  const [d, setD] = useState(() => (p ? readDesk(p) : null)), { route } = useStore();
  const open = (a) => setD((o) => { const s = ["l", "r", "b"].find((x) => o[x].includes(a)) || SLOT[a]; return { ...o, [s]: o[s].includes(a) ? o[s] : [...o[s], a], cur: { ...o.cur, [s]: a }, big: o.big && o.big !== s ? "" : o.big }; });
  useEffect(() => { if (p && app && SCREENS[app]) { open(app); history.replaceState(null, "", link(p.name)); store.set({ route: { p: p.name, app: "" } }); } }, [route]);
  useEffect(() => { if (!p || !d) return undefined; const id = setTimeout(() => { keep.set("desk." + p.name, JSON.stringify(d)); if (!window.WS_DEMO) post("/api/do", { op: "desk.set", p: p.name, desk: d }).catch(() => {}); }, 500); return () => clearTimeout(id); }, [d]);
  const G = GLOBAL[app] || GLOBAL[""], own = ["store", "servers", "monitor", "settings", "chrome"].includes(app);
  return <div class="computer"><Side p={p} app={app} shown={p && d ? ["l", "r", "b"].map((s) => d.cur[s]) : []} />{p ? <Desk p={p} d={d} setD={setD} /> : own ? <div class="desk"><section class="pane"><Pane.Provider value={{}}><div class="app"><G p={{ name: "", url: "", git: {} }} on /></div></Pane.Provider></section></div> : <main class="page"><Top app={app} /><G /></main>}</div>;
}
const today = () => new Date().toLocaleDateString(L("en-GB", "ar-u-nu-latn"), { weekday: "long", day: "numeric", month: "long" });
const Top = ({ app }) => <header class="top"><div><h1>{appName(app || "overview")}</h1>{!app && <p>{today()}</p>}</div><IconBtn icon="translate" label={L("Look and language", "الشكل واللغة")} onClick={openLooks} />{app !== "tasks" && <Btn kind="main" icon="plus" onClick={openNew}>{L("New project", "مشروع جديد")}</Btn>}</header>;

// --------------------------------------------------------------- on a phone
function Prompt({ p }) {
  const [t, setT] = useState(""), [now, setNow] = useState(null);
  useLoop(async (on) => { const r = await get("/api/now", { p: p.name }); if (on()) setNow(r); return 2500; }, [p.name, p.state]);
  const send = async (e) => { e.preventDefault(); const x = t.trim(); if (!x) return; try { await post("/api/say", { p: p.name, w: "claude", text: x }); setT(""); openApp("claude"); } catch (er) { toast(er.message, true); } };
  if (p.state === "ask") return <AskCard p={p} bare />;
  if (p.state === "off" || p.state === "down") return <section class="card"><h3>{L("This project is off", "المشروع مطفي")}</h3><p class="say">{L("Starting it brings back the same conversation.", "لما تشغّله بيرجع لنفس المحادثة.")}</p><Btn kind="main" icon="play" onClick={() => upProject(p.name)}>{L("Start", "شغّله")}</Btn></section>;
  return <section class="card promptbox"><button type="button" onClick={() => openApp("claude")}><State s={p.state} />{now?.last && <p dir={dirOf(now.last)}>{now.last}</p>}</button><form onSubmit={send}><input value={t} dir="auto" onInput={(e) => setT(e.currentTarget.value)} placeholder={L("Message Claude", "اكتب لـ Claude")} aria-label={L("Message Claude", "اكتب لـ Claude")} enterkeyhint="send" /><button type="submit" class="send" aria-label={L("Send", "ابعث")} disabled={!t.trim()}><Icon n="arrow-up" /></button></form></section>;
}
function ProjectHome({ p }) {
  const { data } = useStore(), { data: s } = useStats(), g = p.git, open = p.tasks.filter((t) => !t.done), ci = s?.ci?.[p.name], sick = data.problems.filter((x) => x.kind === "server" && p.servers.includes(x.key.replace(/\.(svc|disk)$/, "")));
  const rows = [["git", [g.dirty > 0 && count(g.dirty, "change"), g.ahead > 0 && L(g.ahead + " to push", g.ahead + " بدهم push")].filter(Boolean).join(L(", ", "، ")) || L("Clean", "نظيف")], ["tasks", open.length ? L(open.length + " open", open.length + " مفتوحة") : L("None", "ولا وحدة")], p.servers.length && ["servers", sick.length ? (sick[0].short ? L(sick[0].short[0].toUpperCase() + sick[0].short.slice(1) + " stopped", sick[0].short + " واقف") : L("Problem", "مشكلة")) : L("Fine", "تمام"), sick.length ? "bad" : "ok"], ci && ["ci", ci === "ok" ? L("Passed", "نجح") : ci === "run" ? L("Running", "عم يشتغل") : L("Failed", "فشل"), ci === "ok" ? "ok" : ci === "run" ? "run" : "bad"], !ci && ["ci", ""], ["files", ""], ["memory", ""], ["info", STAGES[p.stage]?.()]].filter(Boolean);
  return <div class="phome"><Prompt key={p.name} p={p} /><ul class="rowsl lines">{rows.map(([a, v, c]) => <li key={a}><button type="button" onClick={() => openApp(a)}><AppIcon id={a} size={22} /><span><b>{appName(a)}</b></span><em class={c}>{v}</em></button></li>)}{p.site && <li><a href={p.url} target="_blank" rel="noopener noreferrer"><Icon n="link-simple" size={22} /><span><b>{L("Site", "الموقع")}</b></span><em class={p.site.ok ? "ok" : "bad"}>{p.site.ok ? L("Up, ", "شغّال، ") + p.site.ms + " ms" : L("Down", "واقع")}</em></a></li>}</ul></div>;
}
function Tabbar({ p, app }) {
  const { data } = useStore(), n = needs(data).length;
  const item = (href, icon, name, on, dot) => <a key={name} href={href} aria-current={on ? "page" : undefined} aria-label={name}><Icon n={icon} size={25} /><span>{name}</span>{dot && <em class={dot} />}</a>;
  if (p) return <nav class="tabbar">{item(link(p.name), "house-simple", L("Home", "الرئيسية"), !app)}{MAIN.map((a) => item(link(p.name, a), APPS[a][2], appName(a), a === app, a === "claude" && p.state === "ask" && "need"))}</nav>;
  const more = () => menu(L("More", "كمان"), ["servers", "store", "chrome", "settings"].map((a) => ({ t: appName(a), icon: APPS[a][2], go: () => go("", a) })));
  return <nav class="tabbar">{item("#/", APPS.overview[2], appName("overview"), !app, n > 0 && "need")}{["projects", "tasks", "monitor"].map((a) => item(link("", a), APPS[a][2], appName(a), a === app))}<button type="button" onClick={more} aria-current={["servers", "store", "chrome", "settings"].includes(app) ? "page" : undefined}><Icon n="dots-three-circle" size={25} /><span>{L("More", "كمان")}</span></button></nav>;
}
function Phone({ p, app }) {
  const [seen, setSeen] = useState([]), key = (p?.name || "") + ":" + app, own = !p && ["store", "servers", "monitor", "settings", "chrome"].includes(app);
  useEffect(() => { if (p && app && !seen.includes(app)) setSeen((s) => [...s.slice(-4), app]); }, [app]);
  const G = GLOBAL[app] || GLOBAL[""];
  return <div class="phone">
    {!p && (own ? <main class="screen own" key={key}><Pane.Provider value={{ phone: true }}><G p={{ name: "", url: "", git: {} }} on phone /></Pane.Provider></main> : <main class="page" key={key}><Top app={app} /><G /></main>)}
    {p && !app && <main class="page"><header class="top proj"><a class="ibtn" href="#/" aria-label={appName("overview")}><Icon n="caret-left" flip /></a><button type="button" onClick={openSwitcher}><h1 dir="auto">{titleOf(p)}</h1><Icon n="caret-down" size={18} /></button><IconBtn icon="translate" label={L("Look and language", "الشكل واللغة")} onClick={openLooks} /></header><ProjectHome p={p} /></main>}
    {p && (app && !seen.includes(app) ? [...seen, app] : seen).map((a) => { const S = SCREENS[a]; return S && <main key={p.name + a} class="screen" hidden={a !== app}><Pane.Provider value={{ phone: true }}><S p={p} on={a === app} phone /></Pane.Provider></main>; })}
    <Tabbar p={p} app={app} />
  </div>;
}

export function Shell() {
  const { data, route } = useStore(), big = useMedia("(min-width: 900px)"), p = project(route.p);
  useEffect(() => { if (p) keep.set("last", p.name); }, [p?.name]);
  useEffect(() => { const k = (e) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openSwitcher(); } }; addEventListener("keydown", k); return () => removeEventListener("keydown", k); }, []);
  if (!data) return <Wait />;
  if (route.p && !p) return <Empty icon="folder-simple" action={<Btn kind="main" onClick={() => go("")}>{L("Back to the overview", "ارجع للرئيسية")}</Btn>}>{L("There is no project called ", "ما في مشروع اسمه ")}{route.p}</Empty>;
  return big ? <Wide key={p?.name || "~"} p={p} app={route.app} /> : <Phone key={p?.name || "~"} p={p} app={(p ? SCREENS[route.app] : GLOBAL[route.app]) ? route.app : ""} />;
}
