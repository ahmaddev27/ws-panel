// What Claude remembers: rules for every project, for this one, and the notes it keeps by itself.
import { useEffect, useRef, useState } from "preact/hooks";
import { act, ago, confirmBox, L, plain, post, titleOf, toast, useLoad } from "../lib.js";
import { Btn, Empty, Icon, IconBtn, openApp, Problem, Wait } from "../parts.jsx";
function Note({ label, hint, doc, save }) {
  const [t, setT] = useState(doc.text), [st, setSt] = useState(""), v = useRef(doc.v), was = useRef(doc.text);
  useEffect(() => { if (t === was.current && doc.text !== was.current) { setT(doc.text); was.current = doc.text; v.current = doc.v; } }, [doc.text]);
  async function keepIt() {
    if (t === was.current) return;
    setSt("…");
    try { if (save) { if (!(await save(t))) throw new Error(""); } else { const r = await post("/api/fs/write", { path: doc.path, text: t, v: v.current || "" }); v.current = r.v; } was.current = t; setSt(L("Saved", "انحفظ")); setTimeout(() => setSt(""), 1800); } catch (e) { setSt(""); if (e.message) toast(e.status === 409 ? L("Claude changed these notes meanwhile. Open them again.", "Claude غيّر هالملاحظات. افتحها من جديد.") : e.message, true); }
  }
  return <label class="field note"><span>{label}<em aria-live="polite">{st}</em></span><textarea rows={Math.min(14, Math.max(4, t.split("\n").length + 1))} dir="auto" value={t} onInput={(e) => setT(e.currentTarget.value)} onBlur={keepIt} placeholder={hint} /></label>;
}
export function Memory({ p }) {
  const { data: m, error, load } = useLoad("/api/memory", { p: p.name }, [p.name]);
  useEffect(() => { const id = setInterval(() => !document.hidden && load(), 9000); return () => clearInterval(id); }, [p.name]);
  if (error && !m) return <div class="pad"><Problem text={error} retry={load} /></div>;
  if (!m) return <Wait />;
  return (
    <div class="pad">
      <section><h3>{L("You tell Claude", "إنت بتقول لـ Claude")}</h3>
        <Note key="all" label={L("In every project", "بكل المشاريع")} hint={L("For example: answer in Arabic, never push without asking me.", "مثلاً: جاوبني بالعربي، وما تعمل push بدون ما تسألني.")} doc={m.all} />
        <Note key={"b" + p.name} label={L("Only in ", "بس بـ ") + titleOf(p)} hint={L("How it is deployed, what to be careful with. Stays on this server.", "كيف بينتشر، ومن شو تنتبه. بيضل على هالسيرفر.")} doc={{ text: m.brief }} save={(t) => act("project.set", { p: p.name, set: { brief: t } })} />
        {m.project && <button type="button" class="linkrow" onClick={() => openApp("code", { file: m.project.path })}><Icon n="file-text" size={19} /><span><b dir="ltr">{m.project.name}</b><small>{m.project.v ? L("Rules that travel with the code", "قواعد بتنتقل مع الكود") : L("Not there yet. Open to write it.", "لسا مش موجود. افتحه واكتبه.")}</small></span><Icon n="caret-right" flip size={15} /></button>}
      </section>
      <section><h3>{L("Claude's own notes", "ملاحظات Claude")}</h3>
        {m.own.length ? <ul class="rowsl">{m.own.map((f) => <li key={f.path}><button type="button" onClick={() => openApp("code", { file: f.path })}><span><b dir="auto">{f.n === "MEMORY.md" ? L("Index", "الفهرس") : f.n.replace(/\.md$/, "").replace(/[-_]/g, " ")}</b><small dir="auto">{plain(f.text).slice(0, 130)}</small></span><time>{ago(f.m)}</time></button>{f.n !== "MEMORY.md" && <IconBtn icon="trash" size={17} label={L("Forget this", "انساها")} onClick={async () => { if (await confirmBox({ title: L("Forget this note?", "ينسى هالملاحظة؟"), text: L("It goes to the trash in Files.", "بتروح للسلة بتطبيق الملفات."), yes: L("Forget it", "انساها"), danger: true })) { await act("fs.trash", { path: f.path }); load(); } }} />}</li>)}</ul> : <Empty icon="brain">{L("Nothing yet. Claude writes down what it learns while you work, and reads it next time.", "لسا ما في إشي. Claude بيكتب شو بيتعلم وإنتو بتشتغلوا، وبيقرأه المرة الجاي.")}</Empty>}
      </section>
    </div>
  );
}
