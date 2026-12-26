// One place to add things for every project: skills, plugins, and tools on the server.
import { useEffect, useRef, useState } from "preact/hooks";
import { act, closeSheet, confirmBox, L, openSheet, toast, upload, useJob, useLoad, useStore } from "../lib.js";
import { Bar, Btn, Empty, Field, Icon, IconBtn, JobBox, JobLog, menu, Pick, Problem, useArg, Wait } from "../parts.jsx";
import { Md } from "../md.jsx";
import { helper } from "./newproject.jsx";
const FROM = () => [["anthropics/skills", L("Anthropic's own skills", "سكيلز Anthropic الرسمية")]];
export function Store() {
  const [tab, setTab] = useState("skills");
  useArg("store", (a) => a.tab && setTab(a.tab));
  return <><Bar title={L("Store", "المتجر")} /><div class="scroll"><div class="pad"><Pick label={L("What", "شو")} value={tab} set={setTab} options={[["skills", L("Skills", "سكيلز")], ["plugins", L("Plugins", "إضافات")], ["tools", L("Tools", "أدوات")]]} /><p class="say lead">{tab === "tools" ? L("Programs on the server. Every project can use them.", "برامج على السيرفر، وكل المشاريع بتقدر تستخدمها.") : L("Added once, ready in every project and every account.", "بتضيفها مرة، وبتصير بكل المشاريع وكل الحسابات.")}</p>{tab === "skills" ? <Skills /> : tab === "plugins" ? <Plugins /> : <Tools />}</div></div></>;
}
function Skills() {
  const { data, error, load } = useLoad("/api/setup"), file = useRef();
  const zip = async (f) => { if (!f) return; try { const r = await upload({ kind: "skill", n: f.name }, f); openSheet({ title: L("Add skills", "ضيف سكيلز"), body: <Choose r={r} done={() => load({ fresh: 1 })} /> }); } catch (e) { toast(e.message, true); } };
  if (error && !data) return <Problem text={error} retry={load} />;
  if (!data) return <Wait />;
  const show = (s) => openSheet({ title: s.name, wide: true, body: <SkillText s={s} gone={() => load({ fresh: 1 })} /> });
  return <>
    <div class="btns"><Btn kind="main" icon="plus" onClick={() => openSheet({ title: L("From GitHub", "من GitHub"), body: <FromRepo done={() => load({ fresh: 1 })} /> })}>{L("Add from GitHub", "ضيف من GitHub")}</Btn><Btn icon="upload-simple" onClick={() => file.current.click()}>{L("Upload a file", "ارفع ملف")}</Btn><input ref={file} type="file" accept=".zip,.skill" hidden onChange={(e) => { zip(e.currentTarget.files[0]); e.currentTarget.value = ""; }} /></div>
    {data.skills.length ? <ul class="rowsl gap">{data.skills.map((s) => <li key={s.dir}><button type="button" onClick={() => show(s)}><span><b dir="auto">{s.name}</b><small dir="auto">{s.description}</small></span><Icon n="caret-right" flip size={15} /></button></li>)}</ul> : <Empty icon="puzzle-piece">{L("A skill teaches Claude to do a job your way: a deploy routine, a design style, a report.", "السكيل بيعلّم Claude يعمل شغلة على طريقتك: نشر، تصميم، تقرير.")}</Empty>}</>;
}
function SkillText({ s, gone }) { const { data, error } = useLoad("/api/skill", { dir: s.dir }); return <><div class="skilltext">{error ? <p class="say">{error}</p> : !data ? <Wait /> : <Md text={data.text.replace(/^---[\s\S]*?---\s*/, "")} />}</div><footer><Btn kind="quiet" icon="trash" onClick={async () => { if (await confirmBox({ title: L("Remove ", "تشيل ") + s.name + L("?", "؟"), text: L("It goes away for every project.", "بتنشال من كل المشاريع."), yes: L("Remove", "شيلها"), danger: true })) { await act("skill.rm", { dir: s.dir }, L("Removed", "انشالت")); gone(); } }}>{L("Remove", "شيلها")}</Btn></footer></>; }
function FromRepo({ done }) {
  const [src, setSrc] = useState(""), { job, run, busy } = useJob(), [r, setR] = useState(null);
  const find = async (s) => { const x = await run("skill.fetch", { src: s }); if (x.ok) setR(x.data); };
  if (r) return <Choose r={r} done={done} />;
  return <form onSubmit={(e) => { e.preventDefault(); find(src.trim()); }}><Field label={L("Repo", "الريبو")} hint={L("Skills are instructions Claude follows, so take them from people you trust.", "السكيلز تعليمات بينفّذها Claude، فخذها من مصدر بتثق فيه.")}><input dir="ltr" value={src} onInput={(e) => setSrc(e.currentTarget.value)} placeholder="owner/repo" autocapitalize="off" autocorrect="off" /></Field><ul class="rowsl">{FROM().map(([x, t]) => <li key={x}><button type="button" disabled={busy} onClick={() => { setSrc(x); find(x); }}><span><b dir="ltr">{x}</b><small>{t}</small></span><Icon n="arrow-down" size={16} /></button></li>)}</ul>{job && <div class="gap"><JobLog job={job} /></div>}<footer><Btn type="submit" kind="main" busy={busy} disabled={!src.trim()}>{L("Look inside", "شوف شو فيه")}</Btn></footer></form>;
}
function Choose({ r, done }) {
  const [on, setOn] = useState(() => new Set(r.skills.length === 1 ? [r.skills[0].path] : [])), flip = (n) => setOn((s) => { const x = new Set(s); x.has(n) ? x.delete(n) : x.add(n); return x; });
  if (!r.skills.length) return <p class="say">{L("No skills in there.", "ما لقيت سكيلز جوّا.")}</p>;
  return <><ul class="picklist tall">{r.skills.map((s) => <li key={s.path}><button type="button" role="checkbox" aria-checked={on.has(s.path)} onClick={() => flip(s.path)}><span><b>{s.name}</b><small dir="auto">{s.description}</small></span><i class="tick" aria-checked={on.has(s.path)}>{on.has(s.path) && <Icon n="check" size={14} />}</i></button></li>)}</ul><footer><Btn kind="main" disabled={!on.size} onClick={async () => { if (await act("skill.install", { id: r.id, paths: [...on] }, L("Added to every project", "انضافت لكل المشاريع"))) { done(); closeSheet(); } }}>{L("Add ", "ضيف ") + (on.size || "")}</Btn></footer></>;
}
function Plugins() {
  const { data, error, load } = useLoad("/api/setup"), { job, run, busy, clear } = useJob(), [n, setN] = useState("");
  if (error && !data) return <Problem text={error} retry={load} />;
  if (!data) return <Wait />;
  const go = async (op, x) => { await run(op, x); load({ fresh: 1 }); };
  return <><form class="inline" onSubmit={(e) => { e.preventDefault(); go("plugin.install", { spec: n.trim() }); }}><input dir="ltr" value={n} onInput={(e) => setN(e.currentTarget.value)} placeholder="name@marketplace" aria-label={L("Plugin", "إضافة")} autocapitalize="off" autocorrect="off" /><Btn type="submit" kind="main" disabled={busy || !n.trim()}>{L("Install", "نزّلها")}</Btn></form><JobBox job={job} clear={clear} />
    {data.plugins.length > 0 && <ul class="rowsl gap">{data.plugins.map((x) => <li key={x.id}><button type="button" onClick={() => menu(x.id, [{ t: x.on ? L("Turn off", "طفّيها") : L("Turn on", "شغّلها"), icon: "power", go: () => go(x.on ? "plugin.disable" : "plugin.enable", { spec: x.id }) }, { t: L("Update", "حدّثها"), icon: "arrows-clockwise", go: () => go("plugin.update", { spec: x.id }) }, { t: L("Remove", "شيلها"), icon: "trash", danger: true, go: () => go("plugin.uninstall", { spec: x.id }) }])}><span><b><bdi>{x.id.split("@")[0]}</bdi></b><small><bdi>{x.id.split("@")[1]} {x.version}</bdi></small></span><span class={"state " + (x.on ? "ok" : "mute")}><i />{x.on ? L("On", "شغّالة") : L("Off", "مطفية")}</span></button></li>)}</ul>}
    <button type="button" class="linkish gap" onClick={() => openSheet({ title: L("Add a marketplace", "ضيف سوق إضافات"), body: <Market run={(s) => go("plugin.marketplace", { src: s })} /> })}>{L("Add a marketplace", "ضيف سوق إضافات")}</button></>;
}
function Market({ run }) { const [s, setS] = useState(""); return <form onSubmit={(e) => { e.preventDefault(); closeSheet(); run(s.trim()); }}><Field label={L("Repo", "الريبو")}><input dir="ltr" value={s} onInput={(e) => setS(e.currentTarget.value)} placeholder="anthropics/claude-plugins-official" autocapitalize="off" /></Field><footer><Btn type="submit" kind="main" disabled={!s.trim()}>{L("Add", "ضيفه")}</Btn></footer></form>; }
function Tools() {
  const { data: { live } } = useStore(), { data, error, load } = useLoad("/api/tools");
  const add = async (t) => { if (window.WS_DEMO || (await confirmBox({ title: L("Install ", "تنزّل ") + t.name + L("?", "؟"), text: [L("This runs on the server, and may ask for the server's password.", "هاد الأمر بيشتغل على السيرفر، وممكن يطلب كلمة سر السيرفر."), live.length > 0 && (t.id === "docker" ? L(`Docker adds network rules of its own to a server that also runs ${live.join(", ")}, so pick a quiet hour for it.`, `‏Docker بيضيف قواعد شبكة خاصة فيه، وهالسيرفر عليه كمان ${live.join(" و ")}، فاختار وقت هادي.`) : L(`Your live services (${live.join(", ")}) are not restarted, and you are asked before a package you already have is changed.`, `خدماتك الشغّالة (${live.join(" و ")}) ما بينعاد تشغيلها، وبيسألك قبل ما تتغيّر أي حزمة موجودة عندك.`))].filter(Boolean).join(" "), code: t.cmd, yes: L("Install", "نزّله") }))) helper(await act("tool.install", { id: t.id }), t.name, { after: () => load({ fresh: 1 }) }); };
  useArg("store", (a) => { if (a.tool && data) { const t = data.find((x) => x.id === a.tool); if (t && !t.v) add(t); } });
  if (error && !data) return <Problem text={error} retry={load} />;
  if (!data) return <Wait />;
  return <ul class="rowsl">{[...data].sort((a, b) => !!b.v - !!a.v).map((t) => <li key={t.id} class="flat"><span><b>{t.name}</b><small>{L(t.en, t.ar)}</small></span>{t.v ? <span class="have"><Icon n="check" size={15} />{t.v !== "yes" && <bdi>{t.v}</bdi>}</span> : <Btn class="small" onClick={() => add(t)}>{L("Install", "نزّله")}</Btn>}</li>)}</ul>;
}
