// The issues of a project's repository, under their milestones. Part of the Tasks screen.
import { useState } from "preact/hooks";
import { act, closeSheet, confirmBox, go, L, openSheet } from "../lib.js";
import { askClaude, Btn, Field, IconBtn, menu, Problem, Wait } from "../parts.jsx";

/** Picks a milestone, then sends `op`. The fields of a new issue go in as children. */
function IssueForm({ op, params, ready = true, milestones, done, label, children }) {
  const [m, setM] = useState("0"), [busy, setBusy] = useState(false);
  const send = async (e) => {
    e.preventDefault();
    if (busy || !ready) return;
    setBusy(true);
    const r = await act(op, { ...params, milestone: +m }, L("Issue created", "انعمل الـ issue"));
    setBusy(false);
    if (r) { closeSheet(); done(); }
  };
  return <form onSubmit={send}>{children}
    <Field label={L("Milestone", "الـ milestone")}><select value={m} onChange={(e) => setM(e.currentTarget.value)}><option value="0">{L("No milestone", "بدون milestone")}</option>{milestones.map((x) => <option key={x.n} value={x.n}>{x.title}</option>)}</select></Field>
    <footer><Btn type="submit" kind="main" busy={busy} disabled={!ready}>{label}</Btn></footer></form>;
}
function NewIssue({ p, milestones, done }) {
  const [title, setTitle] = useState(""), [body, setBody] = useState("");
  return <IssueForm op="issue.new" params={{ p, title, body }} ready={!!title.trim()} milestones={milestones} done={done} label={L("Create", "اعمله")}>
    <Field label={L("Title", "العنوان")}><input dir="auto" maxLength="200" value={title} onInput={(e) => setTitle(e.currentTarget.value)} /></Field>
    <Field label={L("Details", "التفاصيل")}><textarea rows="5" dir="auto" value={body} onInput={(e) => setBody(e.currentTarget.value)} /></Field>
  </IssueForm>;
}
export const noteToIssue = (p, t, milestones, done) => openSheet({ title: L("Make it an issue", "حوّلها لـ issue"), body: <><p class="say" dir="auto">{t.t}</p><IssueForm op="task.issue" params={{ p, id: t.id }} milestones={milestones} done={done} label={L("Create the issue", "اعمل الـ issue")} /></> });

const forClaude = (i) => L(`Work on GitHub issue #${i.n}: ${i.title}\n${i.url}\nMake a branch for this issue, and open a pull request that says \`Closes #${i.n}\`.`,
  `اشتغل على الـ issue رقم #${i.n} من GitHub : ${i.title}\n${i.url}\nاعمل فرع لهاد الـ issue ، وافتح pull request مكتوب فيه \`Closes #${i.n}\`.`);

function IssueRow({ p, i, done }) {
  const close = async () => {
    if (await confirmBox({ title: L(`Close issue #${i.n}?`, `تسكّر الـ issue رقم #${i.n} ؟`), text: i.title, yes: L("Close it", "سكّره") })
      && await act("issue.close", { p, n: i.n }, L("Closed", "تسكّر"))) done();
  };
  const more = () => menu("#" + i.n + " " + i.title, [{ t: L("Give it to Claude", "اعطيها لـ Claude"), icon: "chat-circle-dots", go: () => askClaude(forClaude(i), p) }, { t: L("Open on GitHub", "افتحه على GitHub"), icon: "github-logo", href: i.url }, { t: L("Close the issue", "سكّر الـ issue"), icon: "check-circle", go: close }]);
  return <li class="task"><div><p dir="auto">{i.title}</p><small><bdi dir="ltr">#{i.n}</bdi>{i.labels.map((x) => <bdi key={x}>{x}</bdi>)}</small></div><IconBtn icon="dots-three" label={L("Options", "خيارات")} onClick={more} /></li>;
}
const day = (due) => new Date(due).toLocaleDateString(L("en-GB", "ar-u-nu-latn"), { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
function Group({ p, m, rows, done }) {
  const all = m.open + m.closed;
  return <div><h3 dir="auto">{m.title || L("No milestone", "بدون milestone")}</h3>
    {m.n > 0 && <p class="say small">{L(`${m.closed} of ${all} closed`, `مسكّر ${m.closed} من ${all}`)}{m.due && L(", due ", "، الموعد ") + day(m.due)}</p>}
    {rows.length > 0 && <ul class="tasks">{rows.map((i) => <IssueRow key={i.n} p={p} i={i} done={done} />)}</ul>}</div>;
}
/** `gh` is the answer of /api/issues with its loader. */
export function Issues({ p, gh }) {
  const { data: d, error, load } = gh, again = () => load({ fresh: 1 });
  if (!d) return error ? <Problem text={error} retry={again} /> : <Wait />;
  if (!d.connected) return <p class="say">{d.error || L("GitHub is not connected.", "حساب GitHub مش مربوط.")} <button type="button" class="linkish" onClick={() => go("", "settings")}>{L("Open Settings", "افتح الإعدادات")}</button></p>;
  const groups = [...d.milestones, { n: 0 }].map((m) => ({ m, rows: d.issues.filter((i) => i.milestone === m.n) })).filter((g) => g.m.n || g.rows.length);
  const add = () => openSheet({ title: L("New issue", "issue جديد"), body: <NewIssue p={p} milestones={d.milestones} done={load} /> });
  return <section class="ghblock"><header class="ghhead"><h2>{L("Issues", "الـ issues")}</h2><Btn icon="plus" disabled={!!d.error} onClick={add}>{L("New issue", "issue جديد")}</Btn></header>
    {d.error && <Problem text={d.error} retry={again} />}
    {groups.map((g) => <Group key={g.m.n} p={p} m={g.m} rows={g.rows} done={load} />)}
    {!groups.length && !d.error && <p class="say">{L("No open issues.", "ما في issues مفتوحة.")}</p>}</section>;
}
