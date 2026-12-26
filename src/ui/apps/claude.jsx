// The conversation of a Claude window: messages from its own record, plus what it is doing right now.
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "preact/hooks";
import { act, ar, count, cx, dirOf, get, keep, L, ltr, post, refresh, shrink, titleOf, toast, touch, upload, useLoop, useStore } from "../lib.js";
import { Bar, Btn, Empty, Icon, IconBtn, menu, openApp, Problem, upProject, useArg, Wait } from "../parts.jsx";
import { Diff, Md } from "../md.jsx";
import { RTL } from "../term.jsx";

const TOOL = {
  Bash: ["terminal", "Command", "أمر"], Read: ["file-text", "Read", "قرأ"], Edit: ["pencil-simple", "Edited", "عدّل"], MultiEdit: ["pencil-simple", "Edited", "عدّل"], Write: ["pencil-simple", "Wrote", "كتب"], NotebookEdit: ["pencil-simple", "Edited", "عدّل"],
  Grep: ["magnifying-glass", "Searched", "دوّر على"], Glob: ["magnifying-glass", "Searched", "دوّر على"], WebFetch: ["globe-simple", "Opened", "فتح صفحة"], WebSearch: ["globe-simple", "Web search", "بحث بالويب"], Skill: ["puzzle-piece", "Skill", "سكيل"],
  Agent: ["robot", "Helper", "مساعد"], Task: ["robot", "Helper", "مساعد"], TodoWrite: ["list-checks", "Plan", "حدّث الخطة"], TaskCreate: ["list-checks", "Plan", "ضاف للخطة"], TaskUpdate: ["list-checks", "Plan", "حدّث الخطة"], AskUserQuestion: ["chat-circle-dots", "Asked", "سأل"], ExitPlanMode: ["list-checks", "Plan ready", "عرض الخطة"],
};
const base = (s) => s.split("/").slice(-2).join("/");
/** Raw items -> what we show. Tool calls that follow each other become one group. */
function arrange(items) {
  const out = [], calls = new Map();
  for (const it of items) {
    if (it.k === "res") { const t = calls.get(it.c); if (t) t.res = it; continue; }
    if (it.k === "tool") { const t = { ...it }; calls.set(it.c, t); const last = out[out.length - 1]; if (last?.k === "steps") last.list.push(t); else out.push({ k: "steps", id: it.id, list: [t] }); continue; }
    out.push(it);
  }
  return out;
}
function Step({ s }) {
  const [open, setOpen] = useState(false), t = TOOL[s.n], icon = t?.[0] || "gear-six", word = t ? L(t[1], t[2]) : s.n.replace(/^mcp__/, "").replace(/__/g, " ");
  const file = /^(Read|Edit|MultiEdit|Write|NotebookEdit)$/.test(s.n), bad = s.res?.err;
  return (
    <li class={cx(bad && "bad", !s.res && "now")}>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}><Icon n={icon} size={17} /><span dir="auto">{s.d || word}</span><code dir="ltr">{file ? base(s.s) : s.s.split("\n")[0]}</code>{bad && <Icon n="warning-circle" size={17} />}</button>
      {open && <div class="detail">{s.old || s.new ? <Diff text={[...(s.old ? s.old.split("\n").map((l) => "-" + l) : []), ...s.new.split("\n").map((l) => "+" + l)].join("\n")} /> : s.s && <pre dir="ltr">{s.s}</pre>}{s.res ? s.res.t && <pre dir="ltr" class={cx("res", bad && "bad")}>{s.res.t}</pre> : <p>{L("Still running", "لسا ما خلص")}</p>}{file && <button type="button" class="linkish" onClick={() => openApp("code", { file: s.s })}>{L("Open in the editor", "افتحه بالمحرر")}</button>}</div>}
    </li>
  );
}
function Steps({ list, live }) {
  const [open, setOpen] = useState(null), show = open ?? list.length < 3, bad = list.filter((s) => s.res?.err).length;
  return <div class="steps">{list.length > 2 && <button type="button" class="sum" aria-expanded={show} onClick={() => setOpen(!show)}><Icon n="caret-down" size={14} />{count(list.length, "step")}{bad > 0 && <em>{L(bad + " failed", bad + " ما زبطوا")}</em>}</button>}<ul>{(show ? list : live ? list.slice(-1) : []).map((s) => <Step key={s.id} s={s} />)}</ul></div>;
}
const PIC = /(?:^|\s)(\/\S*\/\.ws-uploads\/([A-Za-z0-9][\w.-]*\.(?:png|jpe?g|webp|gif)))(?=\s|$)/gi, FILE = /(?:^|\s)\/\S*\/\.ws-uploads\/([A-Za-z0-9][\w.-]*)(?=\s|$)/g;
function Mine({ m, p }) {
  const pics = [...m.t.matchAll(PIC)].map((x) => x[2]), files = [...m.t.replace(PIC, " ").matchAll(FILE)].map((x) => x[1].replace(/^\d{4}-\d{6}-\w{4}-/, "")), text = m.t.replace(PIC, "").replace(FILE, "").trim(), src = (f) => (window.WS_DEMO ? window.WS_DEMO.pic : "/api/up?" + new URLSearchParams({ p, f }));
  return <div class={cx("me", m.wait && "waiting")}>{pics.map((f) => <a key={f} href={src(f)} target="_blank" rel="noopener"><img src={src(f)} alt={L("Photo you sent", "صورة بعثتها")} loading="lazy" /></a>)}{files.map((f) => <span class="att"><Icon n="file-text" size={17} /><bdi>{f}</bdi></span>)}{m.img && !pics.length && <span class="att"><Icon n="image" size={17} />{L("Photo", "صورة")}</span>}{text && <p dir={dirOf(text)}>{text}</p>}</div>;
}

/** Claude's question, with its real text and one button for each choice. */
export function sayOpt(t) {
  if (!ar()) return "";
  if (/^yes$/i.test(t)) return "نعم، كمّل"; if (/^yes, i trust/i.test(t)) return "نعم، بثق بهالمجلد"; if (/^yes, /i.test(t)) return "نعم، وما تسألني مرة ثانية"; if (/^no, exit/i.test(t)) return "لا، اطلع"; if (/^no\b/i.test(t)) return "لا";
  return "";
}
/** What the question is about, in one line. The real text always stays below it. */
export function about(tail) {
  const s = tail.join("\n"), first = (tail.find((l) => l.trim()) || "").trim();
  if (/trust this folder/i.test(s)) return [L("Do you trust this folder?", "بتثق بهالمجلد؟"), L("Asked once per folder. If the code is yours or you know where it came from, say yes.", "بيسأل مرة وحدة لكل مجلد. إذا الكود إلك أو بتعرف مصدره، اختار نعم.")];
  if (/login method/i.test(s)) return [L("Sign-in needed", "لازم تسجيل دخول"), L("Easiest from Settings, under Claude accounts. Then restart Claude.", "الأسهل من الإعدادات، قسم حسابات Claude، وبعدها أعد تشغيل Claude.")];
  if (/^bash command/i.test(first)) return [/(^|[\s;&|(])(ssh|scp|sftp|rsync)\s/m.test(s) ? L("Claude wants to use a server", "Claude بده يدخل على سيرفر") : L("Claude wants to run a command", "Claude بده يشغّل أمر")];
  if (/^(edit|create|write|update|overwrite)\b.*file/i.test(first)) return [L("Claude wants to edit a file", "Claude بده يعدّل ملف")];
  if (/^fetch/i.test(first)) return [L("Claude wants to open a web page", "Claude بده يفتح صفحة ويب")];
  if (/plan/i.test(s) && /proceed|ready to code/i.test(s)) return [L("The plan is ready", "الخطة جاهزة")];
  return [L("Claude has a question", "Claude بيسألك")];
}
/** The question without the words the card already says itself. */
export function gist(tail) {
  const l = [...tail]; const trim = () => { while (l.length && !l[0].trim()) l.shift(); while (l.length && !l[l.length - 1].trim()) l.pop(); };
  trim(); if (/^\s*(bash command|edit file|create file|write file|fetch)\s*$/i.test(l[0] || "")) l.shift(); trim();
  for (let i = l.length - 1; i >= 0; i--) if (/^\s*(Rule \S+.* (overrides|requires|from) |\/permissions to )/.test(l[i])) l.splice(i, 1); // why it asks, in Claude Code's own terms
  trim(); if (l.length > 1 && /^\s*(do you want|would you like)[^\n]*\?\s*$/i.test(l[l.length - 1])) l.pop(); trim();
  return l;
}
/** Yes and No get two plain buttons. Anything longer keeps its own words, one under the other. */
export const simple = (opts) => opts.length === 2 && /^yes$/i.test(opts[0].t) && /^no\b/i.test(opts[1].t);
function Ask({ now, p, w, step }) {
  // the command as Claude wrote it down, when that is what the screen is asking about: the screen itself cuts long ones
  const own = step?.n === "Bash" && now.tail.some((l) => l.trim() && step.s.split("\n").some((x) => x.trim() && (l.includes(x.trim()) || x.includes(l.trim()))));
  const [busy, setBusy] = useState(-1), body = own ? step.s.split("\n") : gist(now.tail), key = (d) => post("/api/keys", { p, w, ...d }).catch((e) => toast(e.message, true));
  useEffect(() => setBusy(-1), [now.id]);
  const pick = async (i) => { setBusy(i); try { await post("/api/choose", { p, w, id: now.id, i }); } catch (e) { toast(e.message, true); setBusy(-1); } };
  const pad = Math.min(...body.filter((l) => l.trim()).map((l) => l.search(/\S/)), 8), [title, more] = about(now.tail);
  return (
    <section class="ask"><h3><i />{title}</h3>{(more || step?.d) && <p dir={dirOf(more || step.d)}>{more || step.d}</p>}
      {body.length > 0 && <pre dir="ltr">{body.filter((l) => !step?.d || l.trim() !== step.d.trim()).map((l, i) => <div key={i} dir={RTL.test(l) ? "rtl" : undefined}>{l.slice(isFinite(pad) ? pad : 0) || " "}</div>)}</pre>}
      {simple(now.opts) ? <div class="two"><Btn kind="main" busy={busy === 0} disabled={busy >= 0} onClick={() => pick(0)}>{L("Allow", "نعم، كمّل")}</Btn><Btn busy={busy === 1} disabled={busy >= 0} onClick={() => pick(1)}>{L("Not now", "لا")}</Btn></div> : <div class="opts">{now.opts.map((o, i) => { const a = sayOpt(o.t); return <button type="button" key={i} class={i || /^no\b/i.test(o.t) ? "" : "first"} disabled={busy >= 0} onClick={() => pick(i)}>{busy === i && <span class="spin" />}<span><b dir="auto">{a || o.t}</b>{(a && o.t.length > 4) || o.d ? <small dir="auto">{[a && o.t.length > 4 ? o.t : "", o.d].filter(Boolean).join(" ")}</small> : null}</span></button>; })}</div>}
      {!simple(now.opts) && <footer>{!now.opts.length && (/[([]y\/n[)\]]/i.test(now.tail.join(" ")) ? <><Btn kind="main" onClick={() => key({ text: "y", enter: true })}>{L("Yes", "نعم")}</Btn><Btn onClick={() => key({ text: "n", enter: true })}>{L("No", "لا")}</Btn></> : <Btn onClick={() => key({ key: "Enter" })}>Enter</Btn>)}<button type="button" onClick={() => key({ key: "Escape" })}>{L("Cancel", "إلغاء")}</button><button type="button" onClick={() => openApp("term")}>{L("Answer in the terminal", "جاوب من الطرفية")}</button></footer>}
    </section>
  );
}

export const QUICK = [
  { t: ["Check production", "شخّص البرودكشن"], icon: "pulse", b: ["Something is wrong in production: \n\nCheck this project's servers over ssh: logs, service state, disk and memory, and the last deploy. Only diagnose for now, change nothing. Give me the most likely cause with evidence, then the fix step by step.", "في مشكلة بالبرودكشن: \n\nافحص السيرفرات المربوطة بهالمشروع عن طريق ssh: اللوجات، حالة الخدمات، التخزين والذاكرة، وآخر نشر. هلأ بس تشخيص، ما تغيّر إشي. اعطيني السبب الأرجح مع الدليل، وبعدين الحل خطوة خطوة."] },
  { t: ["Review my changes", "راجع التغييرات"], icon: "git-commit", b: ["Review the uncommitted changes. Any mistakes, anything missing? Short bullet points, then suggest a commit message.", "راجع التغييرات اللي لسا بدون commit: في أخطاء أو إشي ناقص؟ لخّصلي بنقاط قصيرة واقترح رسالة commit."] },
  { t: ["Set up CI/CD", "جهّز CI/CD"], icon: "rocket", b: ["Set up GitHub Actions for this project: one workflow that checks the code and runs the tests on every push, and one that deploys when I merge to main.\nUse runs-on: [self-hosted, NAME].\nLook at the project first and show me the plan before writing. Secrets stay in GitHub Secrets, not in files.", "جهّز GitHub Actions لهالمشروع: workflow يفحص الكود ويشغّل الاختبارات على كل push، وworkflow ينشر لما أدمج على main.\nاستخدم runs-on: [self-hosted, NAME].\nشوف المشروع أول واعرض علي الخطة قبل ما تكتب، والأسرار بتضل بـ GitHub Secrets مش جوّا الملفات."] },
  { t: ["Where did we stop?", "وين وصلنا؟"], icon: "list-checks", b: ["Sum up where this project stands: what is done, what is left, and the next step.", "لخّص وين وصلنا بهالمشروع: شو خلص، شو ضايل، وشو الخطوة الجاي."] },
];
const CMDS = [["/compact", "Sum up and go on", "لخّص المحادثة وكمّل", "archive"], ["/clear", "New conversation", "محادثة جديدة", "chat-circle-dots"], ["/model", "Change the model", "غيّر الموديل", "robot"], ["/usage", "Subscription usage", "استهلاك الاشتراك", "pulse"]];

function Composer({ p, w, now, sent }) {
  const key = "draft." + p + "." + w, [t, setT] = useState(() => keep.get(key, "")), [files, setFiles] = useState([]), [busy, setBusy] = useState(false), { data } = useStore(), area = useRef(), pick = useRef();
  useArg("claude", (a) => { if (a.draft && w === "claude") { setT(a.draft); area.current?.focus(); } });
  useEffect(() => { const id = setTimeout(() => keep.set(key, t), 250); return () => clearTimeout(id); }, [t]);
  useLayoutEffect(() => { const a = area.current, max = innerHeight * 0.34; a.style.height = "0"; const h = a.scrollHeight + 3; a.style.height = Math.min(h, max) + "px"; a.style.overflowY = h > max ? "auto" : "hidden"; }, [t]);
  function add(list) {
    for (const f of list) {
      const x = { id: Math.random(), name: f.name || L("Photo", "صورة"), url: /^image\//.test(f.type) ? URL.createObjectURL(f) : "" };
      setFiles((o) => [...o, x]);
      shrink(f).then(({ blob, name }) => upload({ p, n: name }, blob)).then((r) => setFiles((o) => o.map((y) => (y.id === x.id ? { ...y, path: r.path } : y))), (e) => { toast(x.name + ": " + e.message, true); setFiles((o) => o.filter((y) => y.id !== x.id)); });
    }
  }
  async function send(text, quiet) {
    const msg = [text.trim(), ...files.map((f) => f.path)].filter(Boolean).join("\n");
    if (!msg || busy || files.some((f) => !f.path)) return;
    setBusy(true);
    try { await post("/api/say", { p, w, text: msg }); if (!quiet) { setT(""); setFiles([]); keep.set(key, ""); } if (!/^[/!]/.test(msg)) sent(msg); } catch (e) { toast(e.message, true); }
    setBusy(false);
  }
  const put = (x) => { setT(x); area.current?.focus(); };
  const quick = () => menu(L("Ready-made prompts", "أوامر جاهزة"), [...(data?.prompts || []).map((x) => ({ t: x.t, icon: "note", go: () => put(x.b) })), ...QUICK.map((x) => ({ t: L(...x.t), icon: x.icon, go: () => put(L(...x.b).replace("NAME", p)) })), ...CMDS.map(([c, en, a, icon]) => ({ t: L(en, a), d: ltr(c), icon, go: () => send(c, true) }))]);
  const off = now.state === "ask" || now.state === "boot" || now.state === "retry", idle = !t.trim() && !files.length;
  return (
    <form class="composer" onSubmit={(e) => { e.preventDefault(); send(t); }} onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); add(e.dataTransfer.files); }}>
      {files.length > 0 && <div class="files">{files.map((f) => <div key={f.id} class={f.path ? "" : "up"}>{f.url ? <img src={f.url} alt="" /> : <Icon n="file-text" />}<bdi>{f.name}</bdi>{!f.path && <span class="spin" />}<IconBtn icon="x" size={15} label={L("Remove", "شيلها")} onClick={() => setFiles((o) => o.filter((y) => y !== f))} /></div>)}</div>}
      <textarea ref={area} rows="1" value={t} dir="auto" placeholder={off ? L("Answer the question first", "جاوب السؤال أول") : L("Message Claude", "اكتب لـ Claude")} aria-label={L("Message Claude", "رسالة لـ Claude")} onInput={(e) => setT(e.currentTarget.value)}
        onPaste={(e) => { const f = [...e.clipboardData.files]; if (f.length) { e.preventDefault(); add(f); } }} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing && !touch()) { e.preventDefault(); send(t); } }} />
      <div class="row"><IconBtn icon="plus" label={L("Attach a photo or file", "أرفق صورة أو ملف")} onClick={() => pick.current.click()} /><input ref={pick} type="file" multiple hidden onChange={(e) => { add(e.currentTarget.files); e.currentTarget.value = ""; }} /><IconBtn icon="lightning" label={L("Ready-made prompts", "أوامر جاهزة")} onClick={quick} /><span />
        {now.state === "busy" && idle ? <button type="button" class="send stop" aria-label={L("Stop Claude", "وقّف Claude")} onClick={() => post("/api/keys", { p, w, key: "Escape" }).catch((e) => toast(e.message, true))}><Icon n="stop" fill size={16} /></button> : <button type="submit" class="send" aria-label={L("Send", "ابعث")} disabled={busy || off || idle || files.some((f) => !f.path)}>{busy ? <span class="spin" /> : <Icon n="arrow-up" />}</button>}</div>
    </form>
  );
}

function Talk({ project, w }) {
  const p = project.name, [c, setC] = useState({ sid: "-", off: 0, h: "", items: [], now: null }), [pend, setPend] = useState([]), [err, setErr] = useState(""), live = useRef(c), box = useRef(), stick = useRef(true), [away, setAway] = useState(false);
  useLoop(async (on) => {
    const s = live.current, r = await get("/api/chat", { p, w, sid: s.sid, off: s.off, h: s.h, ...(s.now ? { wait: 1 } : {}) }).catch((e) => { if (e.offline) throw e; if (on()) setErr(e.message); return null; });
    if (!r || !on()) return 3000;
    setErr(""); if (s.now && s.now.state !== r.now.state) refresh();
    live.current = { sid: r.sid, off: r.off, h: r.h, now: r.now, items: r.reset ? r.items : [...s.items, ...r.items] }; setC(live.current);
    if (r.items.some((i) => i.k === "me")) setPend((o) => o.filter((x) => !r.items.some((i) => i.k === "me" && i.t.trim() === x.t.trim())));
    if (r.reset && s.now) setPend([]);
    return 120;
  }, [p, w]);
  const list = useMemo(() => arrange(c.items), [c.items]), now = c.now;
  useLayoutEffect(() => { const b = box.current; if (b && stick.current) b.scrollTop = b.scrollHeight; }, [list, pend, now?.state, now?.id]);
  if (err) return <div class="pad"><Problem text={err} /></div>;
  if (!now) return <Wait />;
  if (now.state === "off" || now.state === "down") return <Empty icon="power" title={L("Claude is off", "Claude مطفي")} action={<Btn kind="main" icon="play" onClick={() => upProject(p)}>{L("Start", "شغّله")}</Btn>}>{L("Starting it brings back the same conversation.", "لما تشغّله بيرجع لنفس المحادثة.")}</Empty>;
  if (now.state === "app") return <Empty icon="device-mobile" title={L("Open in the Claude app", "مفتوح بتطبيق Claude")} action={<a class="btn main" href="https://claude.ai/code" target="_blank" rel="noopener noreferrer"><Icon n="arrow-square-out" size={18} /><span>{L("Open the app", "افتح التطبيق")}</span></a>}>{L("Look for it in the Code tab. To chat here instead, change the mode in Project.", "بتلاقيه بتبويب Code. لتدردش من هون، غيّر الوضع من تطبيق المشروع.")}</Empty>;
  const last = list.length && list[list.length - 1].k === "steps" ? list[list.length - 1] : null, step = now.state === "ask" && last && !last.list[last.list.length - 1].res ? last.list[last.list.length - 1] : null, tail = now.tail?.join(" ") || "", login = /logged in|log ?in|auth login/i.test(tail);
  return (
    <div class="chat">
      <div class="talk" ref={box} onScroll={(e) => { const b = e.currentTarget, d = b.scrollHeight - b.scrollTop - b.clientHeight; stick.current = d < 60; setAway(d > 500); }}><div class="col">
        {!list.length && now.state === "idle" && <div class="hello"><h2 dir="auto">{titleOf(project)}</h2>{QUICK.map((x) => <button type="button" key={x.t[0]} onClick={() => openApp("claude", { draft: L(...x.b).replace("NAME", p) })}><Icon n={x.icon} />{L(...x.t)}</button>)}</div>}
        {list.map((m) => m.k === "me" ? <Mine key={m.id} m={m} p={p} /> : m.k === "ai" ? <div key={m.id} class={cx("ai", m.err && "bad")}><Md text={m.t} /></div> : m.k === "steps" ? (step && m === last ? m.list.length > 1 && <Steps key={m.id} list={m.list.slice(0, -1)} /> : <Steps key={m.id} list={m.list} live={now.state === "busy" && m === last} />) : m.k === "out" ? <pre key={m.id} class="out" dir="ltr">{m.t}</pre> : <div key={m.id} class="mark">{m.k === "cmd" ? <code dir="ltr">{m.t}</code> : m.t === "compact" ? L("Summed up to here", "تلخّصت المحادثة لهون") : L("Stopped", "وقّفته")}</div>)}
        {pend.map((m, i) => <Mine key={"w" + i} m={{ ...m, wait: 1 }} p={p} />)}
        {now.state === "busy" && <div class="working"><span class="dots"><i /><i /><i /></span>{L("Working", "عم يشتغل")}{now.spin && <small dir="ltr">{(/\(([^)]*)\)/.exec(now.spin) || ["", ""])[1].replace(/\s*[·•]?\s*esc to interrupt/i, "")}</small>}</div>}
        {now.state === "boot" && <div class="working"><span class="spin" />{L("Claude is starting", "Claude عم يفتح")}</div>}
        {now.state === "ask" && <Ask now={now} p={p} w={w} step={step} />}
        {now.state === "retry" && <section class="ask bad"><h3><i />{L("Claude keeps stopping", "Claude عم يوقف كل ما يشتغل")}</h3><pre dir="ltr">{now.tail.join("\n")}</pre><footer>{login && <Btn kind="main" onClick={() => openApp("settings")}>{L("Sign in", "سجّل دخول")}</Btn>}<Btn kind={login ? "" : "main"} onClick={() => act("project.restart", { p, w })}>{L("Try now", "جرّب هلأ")}</Btn></footer></section>}
      </div></div>
      {away && <button type="button" class="down" aria-label={L("Latest", "آخر المحادثة")} onClick={() => box.current.scrollTo({ top: 1e9, behavior: "smooth" })}><Icon n="arrow-down" /></button>}
      <Composer key={p + w} p={p} w={w} now={now} sent={(t) => { stick.current = true; setPend((o) => [...o, { k: "me", t }]); }} />
    </div>
  );
}
export function Claude({ p }) {
  const wins = p.wins.filter((w) => w.startsWith("claude")), [w, setW] = useState("claude"), cur = wins.includes(w) ? w : "claude";
  const add = async () => { const r = await act("window.add", { p: p.name, kind: "claude" }); if (r) setW(r.w); };
  const more = () => menu("Claude", [
    p.state !== "off" && { t: L("Second conversation", "محادثة ثانية"), d: L("A separate Claude in the same project", "Claude منفصل على نفس المشروع"), icon: "plus", go: add },
    { t: L("Open in the Claude app", "افتح بتطبيق Claude"), d: L("Code tab, same conversation", "تبويب Code، نفس المحادثة"), icon: "device-mobile", href: "https://claude.ai/code" },
    p.state !== "off" && { t: L("Restart Claude", "أعد تشغيل Claude"), d: L("Comes back to the same conversation", "بيرجع لنفس المحادثة"), icon: "arrows-clockwise", go: () => act("project.restart", { p: p.name }, L("Restarting", "عم يرجع")) },
    /-\d$/.test(cur) && { t: L("Close this conversation", "سكّر هالمحادثة"), icon: "x", danger: true, go: () => act("window.rm", { p: p.name, w: cur }) },
  ]);
  const tabs = wins.length > 1 && <div class="tabs">{wins.map((x, i) => <button type="button" key={x} aria-pressed={x === cur} onClick={() => setW(x)}>{i ? L("Chat ", "محادثة ") + (i + 1) : L("Main", "الأساسية")}{p.states[x] === "ask" && <i />}</button>)}</div>;
  return <><Bar title="Claude" end={<IconBtn icon="dots-three" label={L("More", "خيارات")} onClick={more} />}>{tabs}</Bar><Talk key={p.name + cur} project={p} w={cur} /></>;
}
