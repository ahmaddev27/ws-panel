import { useState } from "preact/hooks";
import { ago, closeSheet, count, L, openSheet, useJob, useLoad } from "../lib.js";
import { askClaude, Btn, Empty, Icon, JobBox, Problem, Wait } from "../parts.jsx";
import { showDiff } from "../md.jsx";
const ST = { "?": ["new", "جديد", "add"], A: ["new", "جديد", "add"], M: ["edited", "تعدّل", "mod"], D: ["deleted", "انحذف", "del"], R: ["renamed", "تغيّر اسمه", "mod"], U: ["conflict", "تعارض", "del"] };
export function Git({ p }) {
  const { data: g, error, load } = useLoad("/api/git", { p: p.name }, [p.name, p.git.dirty, p.git.ahead, p.git.behind, p.git.branch]), { job, run, busy, clear } = useJob(), [msg, setMsg] = useState("");
  const op = async (o, extra) => { const r = await run("git." + o, { p: p.name, ...extra }); load(); return r.ok; };
  if (error && !g) return <div class="pad"><Problem text={error} retry={load} /></div>;
  if (!g) return <Wait />;
  if (!g.on) return <Empty icon="git-branch" title={L("No git here yet", "هالمجلد لسا مش git")} action={<Btn kind="main" onClick={() => askClaude(L("Turn this folder into a git repo: write a fitting .gitignore, then the first commit. After that ask me whether to put it on GitHub.", "حوّل هالمجلد لـ git repo: اعمل ‎.gitignore مناسب للمشروع، وبعدين أول commit. وبعدها اسألني إذا بدي أرفعه على GitHub."))}>{L("Let Claude set it up", "خلّي Claude يجهّزه")}</Btn>}>{L("Git keeps every version of your work.", "git بيحفظ كل نسخة من شغلك.")}</Empty>;
  const commit = async (push) => { if (await op("commit", { message: msg })) { setMsg(""); if (push) await op("push"); } };
  const branches = () => openSheet({ title: L("Branches", "الفروع"), body: <Branches g={g} pick={(b) => { closeSheet(); op("branch", { message: b }); }} /> });
  const sync = !g.remote ? L("Only on this server", "على هالسيرفر بس") : !g.up ? L("Not on GitHub yet", "لسا مش مرفوع") : g.ahead || g.behind ? [g.ahead && L(g.ahead + " to push", g.ahead + " بدهم push"), g.behind && L(g.behind + " to pull", g.behind + " بدهم pull")].filter(Boolean).join(L(", ", "، ")) : L("Same as GitHub", "زي اللي على GitHub");
  return (
    <div class="pad">
      <div class="branch"><button type="button" onClick={branches}><Icon n="git-branch" size={18} /><b dir="ltr">{g.branch || "main"}</b><Icon n="caret-down" size={14} /></button><span>{sync}</span></div>
      <div class="btns even"><Btn icon="arrow-down" kind={g.behind ? "main" : ""} disabled={busy || !g.remote} onClick={() => op("pull")}>Pull</Btn><Btn icon="arrow-up" kind={g.ahead || (g.remote && !g.up) ? "main" : ""} disabled={busy || !g.remote} onClick={() => op("push")}>Push</Btn>{g.repo && !/^(main|master)$/.test(g.branch) && g.up ? <Btn icon="git-pull-request" disabled={busy} onClick={() => op("pr")}>PR</Btn> : <Btn icon="arrows-clockwise" disabled={busy || !g.remote} onClick={() => op("fetch")}>Fetch</Btn>}</div>
      <JobBox job={job} clear={clear} />
      {g.files.length > 0 ? <section><h2>{count(g.dirty, "change")}</h2><ul class="changes">{g.files.map(([st, f]) => { const k = ST[st.trim()[0]] || ST.M; return <li key={f}><button type="button" onClick={() => showDiff(p.name, f)}><i class={k[2]} title={L(k[0], k[1])} /><span><b dir="ltr">{f.split("/").pop()}</b><small dir="ltr">{f.split("/").slice(0, -1).join("/")}</small></span><em>{L(k[0], k[1])}</em></button></li>; })}</ul>
        <form class="commit" onSubmit={(e) => { e.preventDefault(); commit(false); }}><input value={msg} dir="auto" onInput={(e) => setMsg(e.currentTarget.value)} placeholder={L("What changed?", "شو تغيّر؟")} aria-label={L("Commit message", "رسالة الـ commit")} /><div class="btns even"><Btn type="submit" kind="main" disabled={busy || !msg.trim()}>Commit</Btn>{g.remote && <Btn disabled={busy || !msg.trim()} onClick={() => commit(true)}>{L("Commit and push", "Commit و Push")}</Btn>}</div>
          <button type="button" class="linkish" onClick={() => askClaude(L("Review the uncommitted changes. If they are fine, commit them with a clear message. If something is wrong, tell me first.", "راجع التغييرات اللي لسا بدون commit. إذا كلها سليمة اعمل commit برسالة واضحة، وإذا في إشي غلط احكيلي أول."))}>{L("Let Claude review and commit", "خلّي Claude يراجعهم ويعمل commit")}</button></form></section> : <p class="quiet">{L("Everything is committed.", "كل إشي معمول له commit.")}</p>}
      {g.commits.length > 0 && <section><h2>{L("History", "السجل")}</h2><ul class="commits">{g.commits.map((c) => <li key={c.id}><p dir="auto">{c.msg}</p><small><code>{c.id}</code>{c.by}<span>{ago(c.at)}</span></small></li>)}</ul></section>}
    </div>
  );
}
function Branches({ g, pick }) { const [n, setN] = useState(""); return <><ul class="picklist">{g.branches.map((b) => <li key={b}><button type="button" onClick={() => b !== g.branch && pick(b)}><code dir="ltr">{b}</code>{b === g.branch && <Icon n="check" size={18} />}</button></li>)}</ul><form class="inline" onSubmit={(e) => { e.preventDefault(); if (n.trim()) pick(n.trim()); }}><input dir="ltr" value={n} onInput={(e) => setN(e.currentTarget.value)} placeholder="fix/login" aria-label={L("New branch", "فرع جديد")} autocapitalize="off" autocorrect="off" /><Btn type="submit" disabled={!n.trim()}>{L("New branch", "فرع جديد")}</Btn></form></>; }
