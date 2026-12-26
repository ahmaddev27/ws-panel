// The small pieces every app is made of.
import { useEffect, useRef, useState } from "preact/hooks";
import { createContext } from "preact";
import { useContext } from "preact/hooks";
import { ICONS } from "./icons.gen.js";
import { act, closeSheet, cx, dirOf, go, keep, L, openSheet, project, STATES, store, titleOf, useMedia, useStore } from "./lib.js";

export const Icon = ({ n, fill, flip, size = 20 }) => <svg class={cx("ic", flip && "flip")} width={size} height={size} viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d={ICONS[fill ? n + "-fill" : n] || ICONS[n]} /></svg>;

// ---- apps
export const APPS = {
  claude: ["Claude", "Claude", "chat-circle"], code: ["Code", "الكود", "code"], files: ["Files", "الملفات", "folder-simple"], term: ["Terminal", "الطرفية", "terminal"], chrome: ["Browser", "المتصفح", "globe-simple"],
  git: ["Git", "Git", "git-branch"], tasks: ["Tasks", "المهام", "check-circle"], ci: ["CI/CD", "CI/CD", "rocket"], memory: ["Memory", "الذاكرة", "brain"], info: ["Project", "المشروع", "identification-card"],
  overview: ["Overview", "نظرة عامة", "squares-four"], projects: ["Projects", "المشاريع", "stack"], store: ["Store", "المتجر", "tote-simple"], servers: ["Servers", "السيرفرات", "hard-drives"], monitor: ["Monitor", "المراقبة", "pulse"], settings: ["Settings", "الإعدادات", "sliders-horizontal"],
};
export const MAIN = ["claude", "code", "term", "chrome"], MINE = ["claude", "code", "files", "term", "chrome", "git", "tasks", "ci", "memory", "info"], SHARED = ["store", "servers", "monitor", "settings"];
export const appName = (id) => L(APPS[id][0], APPS[id][1]);
export const AppIcon = ({ id, size = 20 }) => <Icon n={APPS[id][2]} size={size} />;
/** Two letters stand for a project wherever its name does not fit. */
export const Badge = ({ p, size = 34 }) => { const t = titleOf(p).trim().split(/[\s_.-]+/), s = /^[\u0600-\u06ff]/.test(t[0]) ? t[0].replace(/^ال/, "")[0] : (t[0][0] + (t[1]?.[0] || t[0][1] || "")).toUpperCase(); return <span class={cx("badge", p.state === "off" && "off")} style={{ width: size, height: size, fontSize: size * 0.36 }} aria-hidden="true">{s}</span>; };

// ---- controls
export const State = ({ s }) => <span class={"state " + STATES[s][1]}><i />{STATES[s][0]()}</span>;
export function Btn({ icon, flip, kind, busy, children, class: k, ...p }) {
  return <button type="button" {...p} disabled={p.disabled || busy} class={cx("btn", kind, k)}>{busy ? <span class="spin" /> : icon && <Icon n={icon} flip={flip} size={18} />}{children && <span>{children}</span>}</button>;
}
export const IconBtn = ({ icon, label, fill, flip, size, class: k, ...p }) => <button type="button" {...p} class={cx("ibtn", k)} aria-label={label} title={label}><Icon n={icon} fill={fill} flip={flip} size={size} /></button>;
export const Field = ({ label, hint, children }) => <label class="field"><span>{label}</span>{children}{hint && <small>{hint}</small>}</label>;
/** A text field that saves itself when you leave it. */
export function SaveField({ label, hint, value, save, area, code, list, ...p }) {
  const [v, setV] = useState(value), [st, setSt] = useState(""), last = useRef(value);
  useEffect(() => { if (value !== last.current) { last.current = value; setV(value); } }, [value]);
  async function commit() {
    if (v === last.current) return;
    setSt("…"); if (await save(v)) { last.current = v; setSt(L("Saved", "انحفظ")); setTimeout(() => setSt(""), 1800); } else setSt("");
  }
  const props = { ...p, value: v, list, dir: code ? "ltr" : "auto", onInput: (e) => setV(e.currentTarget.value), onBlur: commit };
  return <label class="field"><span>{label}<em aria-live="polite">{st}</em></span>{area ? <textarea rows="4" {...props} /> : <input {...props} onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()} />}{hint && <small>{hint}</small>}</label>;
}
export const Switch = ({ on, set, label, hint, disabled }) => <button type="button" class="switch" role="switch" aria-checked={!!on} disabled={disabled} onClick={() => set(!on)}><span><b>{label}</b>{hint && <small>{hint}</small>}</span><i /></button>;
export const Pick = ({ value, set, options, label }) => <div class="pick" role="radiogroup" aria-label={label}>{options.map(([k, t]) => <button type="button" role="radio" aria-checked={k === value} key={k} onClick={() => k !== value && set(k)}>{typeof t === "function" ? t() : t}</button>)}</div>;
export const Meter = ({ label, value, note }) => <div class={cx("meter", value >= 90 && "bad")}><span>{label}</span><b>{value}%</b><div role="meter" aria-label={label} aria-valuenow={value} aria-valuemin="0" aria-valuemax="100"><i style={{ width: Math.max(1, Math.min(100, value)) + "%" }} /></div>{note && <small>{note}</small>}</div>;
export const Empty = ({ icon, title, children, action }) => <div class="empty">{icon && <Icon n={icon} size={34} />}{title && <b>{title}</b>}<p>{children}</p>{action}</div>;
export const Wait = () => <div class="wait"><span class="spin" /></div>;
export const Problem = ({ text, retry }) => <div class="problem" role="alert"><Icon n="warning-circle" /><p dir={dirOf(text)}>{text}</p>{retry && <Btn onClick={retry}>{L("Try again", "جرّب مرة ثانية")}</Btn>}</div>;
export function JobLog({ job, title }) {
  const ref = useRef();
  useEffect(() => { if (ref.current) ref.current.scrollTop = 1e9; });
  if (!job) return null;
  return <div class={cx("joblog", job.done && (job.ok ? "ok" : "bad"), job.data?.asks && "told")} aria-live="polite"><b>{!job.done ? <span class="spin" /> : <Icon n={job.ok ? "check-circle" : "warning-circle"} fill />}{title || (!job.done ? L("Working on it", "عم ينفّذ") : job.ok ? L("Done", "تم") : L("That did not work", "ما زبطت"))}</b>{job.out.length > 0 && <pre ref={ref} dir="ltr">{job.out.map((l, i) => <div key={i} dir={dirOf(l)}>{l}</div>)}</pre>}</div>;
}
export const JobBox = ({ job, clear }) => job && <div class="jobbox"><JobLog job={job} />{job.done && <IconBtn icon="x" label={L("Close", "سكّر")} onClick={clear} />}</div>;
export const Cmd = ({ text, onCopy }) => <div class="cmd" dir="ltr"><code>{text}</code><IconBtn icon="copy" label={L("Copy", "انسخ")} onClick={() => onCopy(text)} /></div>;
/** An app's top line. In a pane it also carries the pane's tabs and its buttons; on a phone it names the app. */
export const Pane = createContext(null);
export function Bar({ title, children, end }) {
  const pane = useContext(Pane), p = useProject(), full = Array.isArray(children) ? children.some(Boolean) : !!children; // on a phone the project's name shows when there is room for it
  return <div class="bar">
    {pane?.tabs?.length > 1 ? <div class="ptabs">{pane.tabs.map((a) => <button type="button" key={a} aria-pressed={a === pane.cur} onPointerDown={(e) => pane.grab(e, a)} onClick={() => pane.show(a)}>{appName(a)}</button>)}</div> : <h2 onPointerDown={(e) => pane?.grab?.(e, pane.cur)}>{title}</h2>}
    <div class="barmain">{children}</div>
    <div class="barend">{end}{pane?.phone && p && !full && <span class="where" dir="auto">{titleOf(p)}</span>}{pane?.close && <><IconBtn icon={pane.big ? "corners-in" : "corners-out"} size={16} label={L("Full size", "كبّرها")} onClick={pane.grow} /><IconBtn icon="x" size={16} label={L("Close", "سكّر")} onClick={pane.close} /></>}</div>
  </div>;
}

// ---- the one dialog that can be open
export function SheetHost() {
  const { sheet } = useStore(), ref = useRef();
  useEffect(() => { const d = ref.current; if (sheet && !d.open) d.showModal(); if (!sheet && d.open) d.close(); }, [sheet]);
  const end = (v) => { sheet?.done?.(v); closeSheet(); };
  return (
    <dialog ref={ref} class={cx("sheet", sheet?.wide && "wide")} aria-label={sheet?.title} onCancel={(e) => { e.preventDefault(); end(false); }} onPointerDown={(e) => { if (e.target === ref.current) end(false); }}>
      {sheet && <div class="in"><header><h2>{sheet.title}</h2><IconBtn icon="x" label={L("Close", "سكّر")} onClick={() => end(false)} /></header>
        {sheet.confirm ? <><p class="say" dir={dirOf(sheet.text)}>{sheet.text}</p>{sheet.code && <pre class="cmdtext" dir="ltr">{sheet.code}</pre>}<footer><Btn kind={sheet.danger ? "danger" : "main"} onClick={() => end(true)}>{sheet.yes}</Btn><Btn onClick={() => end(false)}>{L("Cancel", "لا، خليها")}</Btn></footer></> : sheet.body}</div>}
    </dialog>
  );
}
export const Toasts = () => <div class="toasts" role="status">{useStore().toasts.map((t) => <div key={t.id} class={t.bad ? "bad" : ""} dir={dirOf(t.text)}>{t.text}</div>)}</div>;
export function menu(title, items) {
  openSheet({ title, body: <div class="menu">{items.filter(Boolean).map((i) => { const c = <><Icon n={i.icon} /><span>{i.t}{i.d && <small>{i.d}</small>}</span></>; return i.href ? <a key={i.t} href={i.href} target="_blank" rel="noopener noreferrer" onClick={closeSheet}>{c}</a> : <button type="button" key={i.t} class={i.danger ? "danger" : ""} onClick={() => { closeSheet(); setTimeout(i.go, 0); }}>{c}</button>; })}</div> });
}

// ---- opening apps, with something to open in them
export const wide = () => matchMedia("(min-width: 900px)").matches;
export function openApp(app, arg, p = store.s.route.p) {
  if (!p && MINE.includes(app)) p = keep.get("last", "") || store.s.data.projects[0]?.name;
  if (arg) store.set({ args: { ...store.s.args, [app]: { ...arg, n: (store.s.args[app]?.n || 0) + 1 } } });
  store.set({ pop: null }); go(p, app);
}
/** What an app was last asked to open. Runs fn once for each request. */
export function useArg(app, fn) { const a = useStore().args[app]; useEffect(() => { if (a) fn(a); }, [a?.n]); }
/** Hand a prompt to Claude. The person reads it and sends it. */
export function askClaude(text, p) {
  const name = p || store.s.route.p || keep.get("last", "");
  keep.set("draft." + name + ".claude", text);
  openApp("claude", { draft: text }, name);
}
export const upProject = (p) => act("project.up", { p }, L("Starting", "عم يفتح"));
export const useProject = () => { const s = useStore(); return project(s.route.p); };
export { useMedia };
