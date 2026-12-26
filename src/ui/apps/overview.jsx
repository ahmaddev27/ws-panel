// The first screen: what needs you, the numbers, and every project at a glance.
import { useEffect, useState } from "preact/hooks";
import { acctName, act, ago, clock, count, cx, dirOf, get, go, L, link, post, project, refresh, span, STAGES, STATES, store, titleOf, toast, used, useLoad, useLoop, useStats, useStore } from "../lib.js";
import { Badge, Btn, Empty, Icon, IconBtn, openApp, Pick, Problem, State, useMedia, Wait } from "../parts.jsx";
import { Bars, Gauge } from "../chart.jsx";
import { about, gist, simple } from "./claude.jsx";
import { sortTasks } from "./tasks.jsx";
import { openNew } from "./newproject.jsx";
import { Fix } from "./monitor.jsx";

const ICON = { site: "globe-simple", cert: "certificate", disk: "hard-drive", mem: "memory", auth: "user-circle", server: "hard-drives", retry: "warning-circle", ci: "rocket", door: "lock-simple" }, TO = { auth: "settings", door: "settings", server: "servers", retry: "term", site: "monitor", cert: "monitor", disk: "monitor", mem: "monitor", ci: "ci" };
export const needs = (d) => [...d.projects.filter((p) => p.state === "ask").map((p) => ({ id: "ask:" + p.name, kind: "ask", p: p.name })), ...d.problems.filter((x) => x.kind !== "ask" && (x.kind !== "auth" || d.projects.length))];

/** Claude's question, answered from wherever you are. */
export function AskCard({ p, bare }) {
  const [now, setNow] = useState(null), [busy, setBusy] = useState(-1);
  useLoop(async (on) => { const r = await get("/api/now", { p: p.name }); if (on()) setNow(r); return 1800; }, [p.name, p.state]);
  useEffect(() => setBusy(-1), [now?.id]);
  if (!now || now.state !== "ask") return bare ? null : <section class="ask"><h3><i />{L("Claude needs you", "Claude مستني جوابك")}</h3></section>;
  const pick = async (i) => { setBusy(i); try { await post("/api/choose", { p: p.name, w: now.w || "claude", id: now.id, i }); setNow({ state: "busy" }); store.set({ h: "" }); setTimeout(refresh, 400); } catch (e) { toast(e.message, true); setBusy(-1); } };
  const [title] = about(now.tail), cmd = now.cmd || gist(now.tail).slice(0, 6).map((l) => l.trim()).join("\n");
  return <section class="ask card"><h3><i />{!bare && <b dir="auto">{titleOf(p)}</b>}<span>{title}</span></h3>{now.d && <p dir={dirOf(now.d)}>{now.d}</p>}{cmd && <pre dir="ltr">{cmd}</pre>}
    {simple(now.opts) ? <div class="two"><Btn kind="main" busy={busy === 0} disabled={busy >= 0} onClick={() => pick(0)}>{L("Allow", "نعم، كمّل")}</Btn><Btn busy={busy === 1} disabled={busy >= 0} onClick={() => pick(1)}>{L("Not now", "لا")}</Btn></div> : <div class="two"><Btn kind="main" onClick={() => openApp("claude", null, p.name)}>{L("Answer", "جاوب")}</Btn></div>}
    {simple(now.opts) && <button type="button" class="linkish" onClick={() => openApp("claude", null, p.name)}>{L("Open the chat", "افتح المحادثة")}</button>}</section>;
}
export function Alerts({ data }) {
  const list = needs(data), asks = list.filter((x) => x.kind === "ask"), rest = list.filter((x) => x.kind !== "ask");
  if (!list.length) return null;
  return <section class="alerts"><h2>{L("Needs you", "بحاجة إلك")}<em>{list.length}</em></h2><div class={cx("alertgrid", asks.length && rest.length && "both")}>{asks.length > 0 && <div class="asks">{asks.map((x) => <AskCard key={x.id} p={project(x.p)} />)}</div>}{rest.length > 0 && <ul class="rowsl">{rest.map((x) => { const p = project(x.p), soon = /^(cert|auth|mem|door)$/.test(x.kind); return <li key={x.id}><button type="button" onClick={() => openApp(TO[x.kind] || "monitor", null, /^(retry|ci)$/.test(x.kind) ? x.p : "")}><i class={cx("sq", soon ? "warn" : "bad")}><Icon n={ICON[x.kind] || "warning-circle"} size={18} /></i><span><b dir="auto">{p ? titleOf(p) : x.kind === "server" ? x.key.replace(/\.(svc|disk)$/, "") : L("This server", "هالسيرفر")}</b><small>{L(x.en || x.ar, x.ar)}</small></span><Icon n="caret-right" flip size={15} /></button></li>; })}</ul>}</div></section>;
}

const Stat = ({ label, value, note, bad, to, gauge }) => <button type="button" class="stat" onClick={to}><span>{label}</span><b class={cx(bad && "bad")}>{value}</b>{gauge != null && <Gauge value={gauge} label={label} />}<small>{note}</small></button>;
const sum = (a) => a.reduce((x, y) => x + y, 0);

export function Overview() {
  const { data, sys } = useStore(), { data: s, load } = useStats(), live = data.projects.filter((p) => !p.hidden);
  useEffect(() => { const id = setInterval(() => !document.hidden && load(), 60000); return () => clearInterval(id); }, []);
  const n = (k) => live.filter((p) => p.state === k).length, tasks = live.flatMap((p) => p.tasks.filter((t) => !t.done).map((t) => ({ p, t }))).sort((a, b) => sortTasks(a.t, b.t)), sites = live.filter((p) => p.site), up = sites.filter((p) => p.site.ok), ms = up.length ? Math.round(sum(up.map((p) => p.site.ms || 0)) / up.length) : 0, u = s?.usage?.[0], cpu = Math.min(100, Math.round((100 * sys.load) / sys.cpus)), mem = used(sys.mem_free, sys.mem_total), disk = used(sys.disk_free, sys.disk_total);
  const week = (k) => (s ? sum(s.days.slice(-7).map((d) => d[k])) : 0), before = (k) => (s ? sum(s.days.slice(-14, -7).map((d) => d[k])) : 0), diff = (k) => { const a = week(k), b = before(k); return !b ? "" : a === b ? L("Same as last week", "زي الأسبوع اللي قبله") : a > b ? L(`${a - b} more than last week`, `أكثر بـ ${a - b} من الأسبوع اللي قبله`) : L(`${b - a} fewer than last week`, `أقل بـ ${b - a} من الأسبوع اللي قبله`); };
  const runs = week("ok") + week("fail");
  return (
    <div class="ov">
      <Alerts data={data} />
      {!data.projects.length && <Start />}
      <section class="stats">
        <Stat label="Claude" value={L(`${n("busy")} working`, n("busy") > 1 ? `${n("busy")} عم يشتغلوا` : n("busy") ? "1 عم يشتغل" : "ولا واحد عم يشتغل")} note={[n("ask") > 0 && L(`${n("ask")} waiting for you`, `${n("ask")} مستني جوابك`), L(`${n("idle")} ready`, `${n("idle")} جاهز`)].filter(Boolean).join(L(", ", "، "))} to={() => go("", "projects")} />
        {u?.five ? <Stat label={L("Subscription", "الاشتراك")} value={Math.round(u.five.pct) + "%"} gauge={u.five.pct} bad={u.five.pct >= 90} note={(u.five.reset ? L(`5-hour limit, resets ${clock(u.five.reset)}`, `حد الـ 5 ساعات، بيتجدد ${clock(u.five.reset)}`) : L("5-hour limit, not in use", "حد الـ 5 ساعات، مش مستخدم هلأ")) + (u.week ? L(`. Week ${Math.round(u.week.pct)}%`, `. الأسبوع ${Math.round(u.week.pct)}%`) : "")} to={() => go("", "settings")} />
          : <Stat label={L("Subscription", "الاشتراك")} value="–" note={L("Shows after Claude's next answer", "بيطلع بعد أول جواب من Claude")} to={() => go("", "settings")} />}
        <Stat label={L("Open tasks", "مهام مفتوحة")} value={tasks.length} note={L(`${tasks.filter((x) => x.t.hot).length} urgent`, `${tasks.filter((x) => x.t.hot).length} مستعجلة`)} to={() => go("", "tasks")} />
        <Stat label={L("Sites", "المواقع")} value={sites.length ? L(`${up.length} of ${sites.length} up`, `${up.length} من ${sites.length} شغّالة`) : "–"} bad={up.length < sites.length} note={sites.length ? (up.length ? L(`Answer in ${ms} ms`, `بيردوا خلال ${ms} ms`) : L("Not answering", "ما بيردوا")) : L("Add an address to a project", "حط رابط موقع بأي مشروع")} to={() => go("", "monitor")} />
        <Stat label={L("Server memory", "ذاكرة السيرفر")} value={mem + "%"} gauge={mem} bad={mem >= 90} note={L(`CPU ${cpu}%, disk ${disk}%`, `المعالج ${cpu}%، التخزين ${disk}%`)} to={() => go("", "monitor")} />
      </section>
      {!s ? <div class="charts wait3"><Wait /></div> : <section class="charts">
        <div><h3>{L("Messages to Claude", "رسائلك لـ Claude")}</h3><p><b>{week("msgs")}</b>{L("this week", "هالأسبوع")}</p><small>{diff("msgs")}</small><Bars rows={s.days.map((d) => ({ d: d.d, v: d.msgs }))} label={L("Messages to Claude", "رسائلك لـ Claude")} unit={L("messages", "رسالة")} /></div>
        <div><h3>{L("Commits", "Commits")}</h3><p><b>{week("commits")}</b>{L("this week", "هالأسبوع")}</p><small>{diff("commits")}</small><Bars rows={s.days.map((d) => ({ d: d.d, v: d.commits }))} label="Commits" unit="commits" /></div>
        <div><h3>{L("CI runs", "فحوصات الـ CI")}</h3><p><b>{runs ? Math.round((100 * week("ok")) / runs) + "%" : "–"}</b>{L("passed", "نجحت")}</p><small>{runs ? L(`${week("fail")} of ${runs} failed this week`, `فشل ${week("fail")} من ${runs} هالأسبوع`) : L("No runs this week", "ما في تشغيلات هالأسبوع")}</small><Bars rows={s.days.map((d) => ({ d: d.d, v: d.ok, bad: d.fail }))} label={L("CI runs", "فحوصات الـ CI")} unit={L("passed", "نجحت")} bad={L("failed", "فشلت")} /></div>
      </section>}
      {live.length > 0 && <ProjectTable list={live} s={s} />}
      <div class="cols">
        <section><header><h2>{L("Tasks", "المهام")}</h2><button type="button" class="linkish" onClick={() => go("", "tasks")}>{L("All tasks", "كل المهام")}</button></header>{tasks.length ? <ul class="mini">{tasks.slice(0, 6).map(({ p, t }) => <li key={t.id}><button type="button" class="tick" role="checkbox" aria-checked="false" aria-label={t.t} onClick={() => act("task.set", { p: p.name, id: t.id, done: true })} /><span><b dir="auto">{t.t}</b><small dir="auto">{titleOf(p)}</small></span>{t.hot && <em>{L("Urgent", "مستعجل")}</em>}</li>)}</ul> : <p class="say">{L("No open tasks.", "ما في مهام مفتوحة.")}</p>}</section>
        <section><header><h2>{L("Latest", "آخر إشي صار")}</h2><button type="button" class="linkish" onClick={() => go("", "monitor")}>{L("Full log", "السجل كامل")}</button></header>{s?.feed.length ? <ul class="mini feed">{s.feed.slice(0, 7).map((e, i) => <li key={i}><Icon n={{ commit: "git-commit", ci: "rocket", warn: "warning-circle", claude: "chat-circle", ok: "check-circle", new: "stack", back: "arrows-clockwise" }[e.k] || "pulse"} size={18} /><span><b dir={dirOf(L(e.en || e.t, e.t))}>{L(e.en || e.t, e.t)}</b><small dir="auto">{e.p && project(e.p) ? titleOf(project(e.p)) + L(", ", "، ") : ""}{ago(e.at)}</small></span></li>)}</ul> : <p class="say">{L("Nothing yet.", "لسا ما صار إشي.")}</p>}</section>
      </div>
    </div>
  );
}
const RANK = { ask: 0, retry: 1, down: 2, busy: 3, boot: 4, idle: 5, on: 5, app: 5, off: 9 };
export const byState = (a, b) => RANK[a.state] - RANK[b.state] || titleOf(a).localeCompare(titleOf(b));
export function ProjectTable({ list, s, full }) {
  const [f, setF] = useState(""), [q, setQ] = useState(""), small = useMedia("(max-width: 899px)"), all = store.s.data.projects;
  const rows = (full && f === "old" ? all.filter((p) => p.hidden) : list.filter((p) => !f || p.stage === f)).filter((p) => (p.name + p.title + p.client + p.space).toLowerCase().includes(q.toLowerCase())).sort(byState);
  const stages = [["", L("All", "الكل")], ...Object.keys(STAGES).filter((k) => list.some((p) => p.stage === k)).map((k) => [k, STAGES[k]()]), ...(full && all.some((p) => p.hidden) ? [["old", L("Archive", "الأرشيف")]] : [])];
  const last = (p) => Math.max(s?.last?.[p.name] || 0, 0), site = (p) => (!p.site ? null : p.site.ok ? <span class="state ok"><i />{p.site.ms} ms</span> : <span class="state bad"><i />{L("Down", "واقع")}</span>);
  return <section class="ptable"><header>{!full && <h2>{L("Projects", "المشاريع")}</h2>}{full && <label class="search"><Icon n="magnifying-glass" size={17} /><input type="search" dir="auto" value={q} onInput={(e) => setQ(e.currentTarget.value)} placeholder={L("Project or client", "مشروع أو عميل")} aria-label={L("Search", "بحث")} /></label>}{!full && <Btn class="small" icon="plus" onClick={openNew}>{L("New", "جديد")}</Btn>}</header>
    {stages.length > 2 && <Pick label={L("Stage", "المرحلة")} value={f} set={setF} options={stages} />}
    {small ? <ul class="rowsl">{rows.map((p) => { const open = p.tasks.filter((t) => !t.done).length; return <li key={p.name}><a href={link(p.name)}><Badge p={p} size={42} /><span><b dir="auto">{titleOf(p)}</b><small dir="auto">{[p.client, STAGES[p.stage]?.(), open > 0 && count(open, "task")].filter(Boolean).join(L(", ", "، "))}</small></span><State s={p.state} /></a></li>; })}</ul>
      : <table><thead><tr><th>{L("Project", "المشروع")}</th><th>{L("Stage", "المرحلة")}</th><th>Claude</th><th>Git</th><th>{L("Tasks", "المهام")}</th><th>{L("Site", "الموقع")}</th><th>{L("Last work", "آخر شغل")}</th></tr></thead><tbody>{rows.map((p) => { const open = p.tasks.filter((t) => !t.done).length, g = p.git; return <tr key={p.name} tabIndex="0" onClick={() => go(p.name)} onKeyDown={(e) => e.key === "Enter" && go(p.name)}><td><a href={link(p.name)}><Badge p={p} size={32} /><span><b dir="auto">{titleOf(p)}</b><small dir="auto">{p.client}</small></span></a></td><td>{STAGES[p.stage]?.()}</td><td><State s={p.state} /></td><td>{[g.dirty > 0 && count(g.dirty, "change"), g.ahead > 0 && L(g.ahead + " to push", g.ahead + " بدهم push")].filter(Boolean).join(L(", ", "، ")) || <span class="none">{L("Clean", "نظيف")}</span>}</td><td>{open || <span class="none">0</span>}</td><td>{site(p) || <span class="none">–</span>}</td><td>{last(p) ? ago(last(p)) : <span class="none">–</span>}</td></tr>; })}</tbody></table>}
    {!rows.length && <p class="say">{L("Nothing matches.", "ما في إشي بهالاسم.")}</p>}</section>;
}
export const Projects = () => { const { data } = useStore(), { data: s } = useStats(); return <div class="ov"><ProjectTable full list={data.projects.filter((p) => !p.hidden)} s={s} /></div>; };
function Start() {
  const { data, load } = useLoad("/api/doctor"), left = (data || []).filter((c) => !c.ok);
  return <section class="start"><h2>{L("Set up", "قبل أول مشروع")}</h2>{left.length > 0 && <ul class="checksl">{left.map((c) => <li key={c.en}><span>{L(c.do_en || c.en, c.todo)}</span><Fix c={c} done={() => load({ fresh: 1 })} /></li>)}</ul>}<Empty icon="stack" title={L("Your first project", "أول مشروع")} action={<Btn kind="main" icon="plus" onClick={openNew}>{L("New project", "مشروع جديد")}</Btn>}>{L("Each project gets its own workspace: files, code, a terminal, and its own Claude.", "كل مشروع بياخد مساحة شغل لحاله: ملفات، كود، طرفية، و Claude خاص فيه.")}</Empty></section>;
}
export function AllTasks() {
  const { data } = useStore(), live = data.projects.filter((p) => !p.hidden), rows = live.flatMap((p) => p.tasks.filter((t) => !t.done).map((t) => ({ p, t }))).sort((a, b) => sortTasks(a.t, b.t)), [t, setT] = useState(""), [to, setTo] = useState(live[0]?.name);
  return <div class="ov"><section>{live.length > 0 && <form class="inline taskform" onSubmit={async (e) => { e.preventDefault(); if (t.trim() && await act("task.add", { p: to, t })) setT(""); }}><input value={t} dir="auto" onInput={(e) => setT(e.currentTarget.value)} placeholder={L("New task", "مهمة جديدة")} aria-label={L("New task", "مهمة جديدة")} /><select value={to} aria-label={L("Project", "المشروع")} onChange={(e) => setTo(e.currentTarget.value)}>{live.map((p) => <option key={p.name} value={p.name}>{titleOf(p)}</option>)}</select><Btn type="submit" kind="main" disabled={!t.trim()}>{L("Add", "ضيف")}</Btn></form>}
    {rows.length ? <ul class="mini big">{rows.map(({ p, t: x }) => <li key={x.id}><button type="button" class="tick" role="checkbox" aria-checked="false" aria-label={x.t} onClick={() => act("task.set", { p: p.name, id: x.id, done: true })} /><span><b dir="auto">{x.t}</b><small dir="auto">{titleOf(p)}{L(", ", "، ")}{ago(x.at)}</small></span>{x.hot && <em>{L("Urgent", "مستعجل")}</em>}<IconBtn icon="chat-circle" label={L("Give it to Claude", "اعطيها لـ Claude")} onClick={() => openApp("claude", { draft: x.t }, p.name)} /></li>)}</ul> : <Empty icon="check-circle" title={L("All clear", "ما ضايل إشي")}>{L("No open tasks in any project.", "ما في مهام مفتوحة بأي مشروع.")}</Empty>}</section></div>;
}
