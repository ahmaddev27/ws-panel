import { useState } from "preact/hooks";
import { act, ago, closeSheet, cx, L, openSheet, useLoad } from "../lib.js";
import { askClaude, Btn, Empty, Icon, IconBtn, menu } from "../parts.jsx";
import { Issues, noteToIssue } from "./issues.jsx";
export const sortTasks = (a, b) => !!b.hot - !!a.hot || b.at - a.at;
function Row({ p, t, toIssue }) {
  const set = (d) => act("task.set", { p: p.name, id: t.id, ...d });
  const more = () => menu(t.t, [{ t: t.hot ? L("Not urgent any more", "مش مستعجل") : L("Mark as urgent", "علّمها مستعجل"), icon: "fire", go: () => set({ hot: !t.hot }) }, { t: L("Edit", "عدّل"), icon: "pencil-simple", go: () => openSheet({ title: L("Edit task", "عدّل المهمة"), body: <Edit p={p} t={t} /> }) }, toIssue && !t.done && { t: L("Make it an issue", "حوّلها لـ issue"), icon: "github-logo", go: () => toIssue(t) }, { t: L("Delete", "احذفها"), icon: "trash", danger: true, go: () => act("task.rm", { p: p.name, id: t.id }, L("Deleted", "انحذفت")) }]);
  return <li class={cx("task", t.done && "done")}><button type="button" class="tick" role="checkbox" aria-checked={!!t.done} aria-label={t.t} onClick={() => set({ done: !t.done })}>{t.done ? <Icon n="check" size={16} /> : null}</button><div><p dir="auto">{t.t}</p><small>{t.hot && !t.done && <em>{L("Urgent", "مستعجل")}</em>}{t.done ? L("Done ", "خلصت ") + ago(t.done) : ago(t.at)}</small></div>{!t.done && <IconBtn icon="chat-circle-dots" label={L("Give it to Claude", "اعطيها لـ Claude")} onClick={() => askClaude(t.t)} />}<IconBtn icon="dots-three" label={L("Options", "خيارات")} onClick={more} /></li>;
}
function Edit({ p, t }) { const [v, setV] = useState(t.t); return <form onSubmit={async (e) => { e.preventDefault(); if (await act("task.set", { p: p.name, id: t.id, t: v }, L("Saved", "انحفظت"))) closeSheet(); }}><textarea rows="4" dir="auto" value={v} onInput={(e) => setV(e.currentTarget.value)} aria-label={L("Task", "المهمة")} /><footer><Btn type="submit" kind="main">{L("Save", "احفظ")}</Btn></footer></form>; }
/** A project on GitHub has its issues above the private list; any other shows the list alone. */
export const Tasks = ({ p }) => (p.git.repo ? <Tracked key={p.name} p={p} /> : <div class="pad"><Notes p={p} /></div>);
function Tracked({ p }) {
  const gh = useLoad("/api/issues", { p: p.name }, [p.name, p.git.repo]), d = gh.data;
  const toIssue = d?.connected && !d.error ? (t) => noteToIssue(p.name, t, d.milestones, gh.load) : null;
  return <div class="pad"><Issues p={p.name} gh={gh} />
    <section class="ghblock">{d?.connected && <h2>{L("Notes", "ملاحظات")}</h2>}<Notes p={p} toIssue={toIssue} /></section></div>;
}
function Notes({ p, toIssue }) {
  const [t, setT] = useState(""), [all, setAll] = useState(false), open = p.tasks.filter((x) => !x.done).sort(sortTasks), done = p.tasks.filter((x) => x.done).sort((a, b) => b.done - a.done);
  return <><form class="inline" onSubmit={async (e) => { e.preventDefault(); if (t.trim() && await act("task.add", { p: p.name, t })) setT(""); }}><input value={t} dir="auto" onInput={(e) => setT(e.currentTarget.value)} placeholder={L("New task", "مهمة جديدة")} aria-label={L("New task", "مهمة جديدة")} enterkeyhint="done" /><Btn type="submit" kind="main" disabled={!t.trim()}>{L("Add", "ضيف")}</Btn></form>
    {open.length ? <ul class="tasks">{open.map((x) => <Row key={x.id} p={p} t={x} toIssue={toIssue} />)}</ul> : <Empty icon="check-circle" title={L("All clear", "ما ضايل إشي")}>{L("Write down what is left. Any task can go to Claude with one tap.", "اكتب اللي ضايل، وأي مهمة بتقدر تعطيها لـ Claude بكبسة.")}</Empty>}
    {done.length > 0 && <><button type="button" class="fold" aria-expanded={all} onClick={() => setAll(!all)}><Icon n="caret-down" size={14} />{L("Done", "خلصت")} ({done.length})</button>{all && <ul class="tasks">{done.map((x) => <Row key={x.id} p={p} t={x} />)}</ul>}</>}</>;
}
