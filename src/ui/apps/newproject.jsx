import { useState } from "preact/hooks";
import { acctName, act, ago, closeSheet, go, L, openSheet, refresh, store, useJob, useLoad, useStore } from "../lib.js";
import { Btn, Field, Icon, JobLog, Pick, Wait } from "../parts.jsx";
import { HelperTerm } from "../term.jsx";

export const helper = (r, title, o = {}) => r && openSheet({ title, wide: true, body: <HelperTerm {...r} {...o} /> });
export const ghLogin = async (done) => helper(await act("gh.login"), L("Connect GitHub", "اربط GitHub"), { wide: true, note: L("Copy the code, open the link, and paste it there. Once you approve, it connects by itself.", "انسخ الكود، افتح الرابط، والصقه هناك. لما توافق بتلاقيه انربط هون."), after: () => { refresh(); if (typeof done === "function") done(); } });
const slug = (s) => s.replace(/\.git$/, "").split(/[/:]/).pop().replace(/[^A-Za-z0-9._-]+/g, "-").replace(/^[^A-Za-z0-9]+/, "").slice(0, 60);
export const openNew = () => openSheet({ title: L("New project", "مشروع جديد"), body: <NewProject /> });

export function NewProject() {
  const { data } = useStore(), [from, setFrom] = useState("gh"), [f, setF] = useState({ name: "", title: "", client: "", repo: "", link: "", account: "default" }), [auto, setAuto] = useState(true), { job, run, busy, clear } = useJob();
  const set = (k) => (e) => setF({ ...f, [k]: e.currentTarget.value }), take = (k) => (e) => { const v = e.currentTarget.value; setF({ ...f, [k]: v, name: auto ? slug(v) : f.name }); };
  async function make(e, sure) {
    e?.preventDefault();
    const r = await run("project.new", { name: f.name, title: f.title, client: f.client, space: "", account: f.account, create: from === "new", repo: from === "gh" || from === "url" ? f.repo : "", link: from === "link" ? f.link : "", sure });
    if (r.ok) { await refresh(); closeSheet(); go(r.data.p, "claude"); }
  }
  if (job) return <div><JobLog job={job} title={!job.done ? L("Getting it ready", "عم أجهّز المشروع") : job.ok ? L("Ready", "جاهز") : job.data?.asks === "live" ? L("This folder is live", "هالمجلد شغّال حي") : L("That did not work", "ما زبط")} />{job.done && !job.ok && <footer><Btn kind="main" onClick={clear}>{job.data?.asks === "live" ? L("Go back", "ارجع") : L("Go back and change it", "ارجع عدّل")}</Btn>{job.data?.asks === "live" && <Btn kind="danger" onClick={() => make(null, true)}>{L("Work in it anyway", "اشتغل فيه رغم هيك")}</Btn>}</footer>}</div>;
  const ready = f.name && (from === "gh" || from === "url" ? f.repo : from === "link" ? f.link : true);
  return (
    <form onSubmit={make}>
      <Pick label={L("Where from", "من وين")} value={from} set={(v) => { setFrom(v); setF({ ...f, repo: "", link: "" }); }} options={[["gh", "GitHub"], ["new", L("New repo", "ريبو جديد")], ["link", L("Folder", "مجلد موجود")], ["url", L("Git link", "رابط git")], ["empty", L("Empty", "فاضي")]]} /><div style={{ height: 18 }} />
      {from === "gh" && <Repos value={f.repo} pick={(r) => setF({ ...f, repo: r, name: auto ? slug(r) : f.name })} />}
      {from === "url" && <Field label={L("Link to the repo", "رابط الريبو")}><input dir="ltr" value={f.repo} onInput={take("repo")} placeholder="git@gitlab.com:me/app.git" autocapitalize="off" /></Field>}
      {from === "link" && <Field label={L("Path on the server", "المسار على السيرفر")} hint={L("It stays where it is, and nothing is added to it.", "بيضل مكانه، وما بنضيف عليه ولا ملف.")}><input dir="ltr" value={f.link} onInput={take("link")} placeholder="/home/me/shop" autocapitalize="off" /></Field>}
      {from === "new" && <p class="say" style={{ marginBottom: 16 }}>{L("Creates a private repo on your GitHub with the same name.", "بينفتح ريبو خاص على حسابك بـ GitHub بنفس الاسم.")}</p>}
      <Field label={L("Folder name", "اسم المجلد")} hint={L("English letters, no spaces.", "بالإنجليزي وبدون مسافات.")}><input dir="ltr" value={f.name} onInput={(e) => { setAuto(false); setF({ ...f, name: e.currentTarget.value.trim() }); }} placeholder="shop-api" autocapitalize="off" autocorrect="off" spellcheck={false} /></Field>
      <div class="duo"><Field label={L("Name you see", "الاسم اللي بيطلعلك")}><input dir="auto" value={f.title} onInput={set("title")} placeholder={L("Optional", "اختياري")} /></Field><Field label={L("Client", "العميل")}><input dir="auto" value={f.client} onInput={set("client")} placeholder={L("Optional", "اختياري")} /></Field></div>
      {data.accounts.length > 1 && <Field label={L("Claude account", "حساب Claude")}><select value={f.account} onChange={set("account")}>{data.accounts.map((a) => <option key={a} value={a}>{acctName(a)}</option>)}</select></Field>}
      <footer><Btn type="submit" kind="main" busy={busy} disabled={!ready}>{L("Create project", "افتح المشروع")}</Btn></footer>
    </form>
  );
}
function Repos({ value, pick }) {
  const { data, error, load } = useLoad("/api/repos"), [q, setQ] = useState(""), have = new Set(store.s.data.projects.map((p) => p.git.repo));
  if (error) return <div class="problem"><p>{error}</p><Btn onClick={() => ghLogin(() => load({ fresh: 1 }))}>{L("Connect GitHub", "اربط GitHub")}</Btn><Btn onClick={() => load({ fresh: 1 })}>{L("Try again", "جرّب مرة ثانية")}</Btn></div>;
  if (!data) return <Wait />;
  const hit = data.filter((r) => (r.nameWithOwner + " " + (r.description || "")).toLowerCase().includes(q.toLowerCase()));
  return <div class="repos"><label class="search"><Icon n="magnifying-glass" size={18} /><input type="search" dir="auto" value={q} onInput={(e) => setQ(e.currentTarget.value)} placeholder={L("Search your repos", "دوّر بالريبوهات")} /></label><ul class="picklist" role="radiogroup">{hit.slice(0, 60).map((r) => <li key={r.nameWithOwner}><button type="button" role="radio" aria-checked={value === r.nameWithOwner} onClick={() => pick(r.nameWithOwner)}><span><code dir="ltr">{r.nameWithOwner}</code><small>{have.has(r.nameWithOwner) ? L("Already here", "موجود عندك") : (r.isPrivate ? L("Private, ", "خاص، ") : L("Public, ", "عام، ")) + ago(r.pushedAt)}</small></span>{value === r.nameWithOwner && <Icon n="check" size={18} />}</button></li>)}{!hit.length && <li class="say">{L("No repo by that name.", "ما في ريبو بهالاسم.")}</li>}</ul></div>;
}
