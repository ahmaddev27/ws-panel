// The file manager.
import { useEffect, useRef, useState } from "preact/hooks";
import { act, ago, bytes, closeSheet, confirmBox, copy, cx, get, keep, L, openSheet, shrink, toast, upload } from "../lib.js";
import { askClaude, Bar, Btn, Empty, Field, Icon, IconBtn, menu, openApp, useArg, Wait } from "../parts.jsx";

const KINDS = [[/\.(png|jpe?g|gif|webp|svg|ico|avif)$/i, "image", 150], [/\.(mp4|webm|mov|mp3|wav|m4a)$/i, "film-strip", 320], [/\.(zip|gz|tgz|rar|7z|tar)$/i, "file-zip", 60], [/\.pdf$/i, "file-pdf", 25], [/\.(jsx?|tsx?|mjs|cjs|vue|svelte)$/i, "file-js", 85], [/\.(css|scss|less)$/i, "file-css", 245], [/\.(html?|blade\.php)$/i, "file-html", 35], [/\.(md|mdx|txt|log)$/i, "file-text", 240], [/\.(json|ya?ml|toml|ini|env.*|conf)$/i, "gear-fine", 280], [/\.(py|php|rb|go|rs|java|sh|sql|c|cpp|cs|kt|swift)$/i, "file-code", 200], [/^(dockerfile|docker-compose.*)/i, "shipping-container", 230]];
export function FileIcon({ n, d, size = 22 }) { const k = d ? ["", "folder", 80] : KINDS.find(([r]) => r.test(n.split("/").pop())) || ["", "file", 250]; return <span class="ficon" style={{ "--ih": k[2] }}><Icon n={k[1]} fill size={size} /></span>; }
const TEXT = /\.(jsx?|tsx?|mjs|cjs|vue|svelte|css|scss|less|html?|md|mdx|txt|log|json|ya?ml|toml|ini|conf|py|php|rb|go|rs|java|sh|sql|c|h|cpp|cs|kt|swift|xml|csv|env.*|lock|gitignore|editorconfig|dart|lua)$|^(dockerfile|makefile|license|\.env.*|\.gitignore)/i, IMG = /\.(png|jpe?g|gif|webp|svg|ico|avif)$/i, SHOW = /\.(pdf|mp4|webm|mov|mp3|wav|m4a)$/i;
const raw = (path, dl) => (window.WS_DEMO ? window.WS_DEMO.pic : "/api/fs/raw?" + new URLSearchParams({ path, ...(dl ? { dl: 1 } : {}) }));

// asked first: a refusal is shown here, and a plain link would open it as a page of its own
async function zip(path, name) {
  try { await get("/api/fs/zip", { path, check: 1 }); } catch (e) { return toast(e.message, true); }
  if (!window.WS_DEMO) Object.assign(document.createElement("a"), { href: "/api/fs/zip?" + new URLSearchParams({ path }), download: name + ".zip" }).click();
}

export function Files({ p }) {
  const [path, setPath] = useState(() => keep.get("files." + p.name, "") || p.path), [d, setD] = useState(null), [sel, setSel] = useState(null), [up, setUp] = useState([]), pick = useRef(), [over, setOver] = useState(false);
  const load = (at = path) => get("/api/fs/list", { path: at }).then(setD, (e) => { toast(e.message, true); if (at !== p.path) setPath(p.path); });
  useEffect(() => { setSel(null); load(); keep.set("files." + p.name, path === p.path ? "" : path); const id = setInterval(() => !document.hidden && load(), 6000); return () => clearInterval(id); }, [path]);
  useArg("files", (a) => a.path && setPath(a.path));
  const home = d?.home || "/home/dev", label = path === p.path ? null : path.startsWith(p.path + "/") ? path.slice(p.path.length + 1).split("/") : null;
  const go = (f) => { const full = path + "/" + f.n; if (f.d) setPath(full); else if (IMG.test(f.n) || SHOW.test(f.n)) openSheet({ title: f.n, wide: true, body: <Preview f={f} path={full} /> }); else if (TEXT.test(f.n) || f.s < 2e5) openApp("code", { file: full }); else more(f); };
  async function send(list) {
    for (const f of list) { const x = { id: Math.random(), n: f.name }; setUp((o) => [...o, x]); try { const { blob, name } = path.includes(".ws-uploads") ? await shrink(f) : { blob: f, name: f.name }; await upload({ dir: path, n: name }, blob); } catch (e) { toast(f.name + ": " + e.message, true); } setUp((o) => o.filter((y) => y !== x)); load(); }
  }
  const done = async (op, a, ok) => { const r = await act(op, a, ok); load(); return r; };
  const ask = (title, value, yes, run) => openSheet({ title, body: <Name value={value} yes={yes} run={run} /> });
  function more(f) {
    const full = path + "/" + f.n;
    menu(f.n, [
      !f.d && { t: L("Open in the editor", "افتحه بالمحرر"), icon: "brackets-curly", go: () => openApp("code", { file: full }) },
      { t: L("Ask Claude about it", "اسأل Claude عنه"), icon: "chat-circle-dots", go: () => askClaude(L("Look at ", "شوف ") + (full.startsWith(p.path + "/") ? full.slice(p.path.length + 1) : full) + ": ") },
      { t: f.d ? L("Download as zip", "نزّله مضغوط") : L("Download", "نزّله"), icon: "download-simple", ...(f.d ? { go: () => zip(full, f.n) } : { href: raw(full, 1) }) },
      { t: L("Rename", "غيّر اسمه"), icon: "pencil-simple", go: () => ask(L("Rename", "غيّر الاسم"), f.n, L("Rename", "غيّره"), (v) => done("fs.move", { path: full, to: path + "/" + v })) },
      { t: L("Move or copy", "انقله أو انسخه"), icon: "folder-open", go: () => setSel({ full, n: f.n }) },
      { t: L("Copy its path", "انسخ المسار"), icon: "copy", go: () => copy(full) },
      { t: L("Delete", "احذفه"), d: L("Goes to the trash, you can bring it back", "بيروح للسلة وبتقدر ترجّعه"), icon: "trash", danger: true, go: () => done("fs.trash", { path: full }, L("Moved to the trash", "انتقل للسلة")) }]);
  }
  const add = () => menu(L("Add here", "ضيف هون"), [{ t: L("Upload files or photos", "ارفع ملفات أو صور"), icon: "upload-simple", go: () => pick.current.click() }, { t: L("New file", "ملف جديد"), icon: "file-plus", go: () => ask(L("New file", "ملف جديد"), "", L("Create", "أنشئه"), async (v) => { if (await done("fs.new", { path: path + "/" + v })) openApp("code", { file: path + "/" + v }); }) }, { t: L("New folder", "مجلد جديد"), icon: "folder-plus", go: () => ask(L("New folder", "مجلد جديد"), "", L("Create", "أنشئه"), (v) => done("fs.mkdir", { path: path + "/" + v })) }]);
  const places = () => menu(L("Go to", "روح على"), [{ t: L("This project", "هالمشروع"), d: p.path, icon: "folder", go: () => setPath(p.path) }, { t: L("Home folder", "المجلد الرئيسي"), d: home, icon: "house-simple", go: () => setPath(home) }, { t: L("Browser downloads", "تنزيلات المتصفح"), icon: "download-simple", go: () => setPath(home + "/Downloads") }, { t: L("Trash", "السلة"), icon: "trash", go: () => openSheet({ title: L("Trash", "السلة"), wide: true, body: <Trash back={load} /> }) }]);
  return (
    <div class={cx("filesapp", over && "over")} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); send([...e.dataTransfer.files]); }}>
      <Bar title={L("Files", "الملفات")} end={<><Btn icon="plus" class="small" onClick={add}>{L("Add", "ضيف")}</Btn><IconBtn icon="dots-three" label={L("Go to", "روح على")} onClick={places} /></>}>
        {path !== "/" && path !== p.path && <IconBtn icon="arrow-left" flip label={L("Up", "لفوق")} onClick={() => setPath(path.split("/").slice(0, -1).join("/") || "/")} />}
        <nav class="crumbs">{label || path === p.path ? <><button type="button" onClick={() => setPath(p.path)}><bdi>{p.name}</bdi></button>{(label || []).map((x, i) => <button type="button" key={i} onClick={() => setPath(p.path + "/" + label.slice(0, i + 1).join("/"))}><bdi>{x}</bdi></button>)}</> : path.split("/").filter(Boolean).slice(-3).map((x, i, a) => <button type="button" key={i} onClick={() => setPath(path.split("/").slice(0, path.split("/").length - a.length + i + 1).join("/"))}><bdi>{x}</bdi></button>)}</nav></Bar>
      <input ref={pick} type="file" multiple hidden onChange={(e) => { send([...e.currentTarget.files]); e.currentTarget.value = ""; }} />
      {sel && <div class="clash"><Icon n="folder-open" size={18} /><p>{L("Open the folder where it should go: ", "افتح المجلد اللي بدك ياه: ")}<bdi>{sel.n}</bdi></p><Btn class="small" kind="main" onClick={async () => { await done("fs.move", { path: sel.full, to: path + "/" + sel.n }); setSel(null); }}>{L("Move here", "انقله هون")}</Btn><Btn class="small" onClick={async () => { await done("fs.copy", { path: sel.full, to: path + "/" + sel.n }); setSel(null); }}>{L("Copy here", "انسخه هون")}</Btn><IconBtn icon="x" size={16} label={L("Cancel", "إلغاء")} onClick={() => setSel(null)} /></div>}
      {!d ? <Wait /> : <div class="scroll"><ul class="flist">{up.map((u) => <li key={u.id}><span class="f"><span class="spin" /><span><b><bdi>{u.n}</bdi></b></span></span></li>)}
        {d.items.map((f) => <li key={f.n}><button type="button" class="f" onClick={() => go(f)}><FileIcon n={f.n} d={f.d} size={28} /><span><b class={f.g ? "g" + f.g : ""}><bdi>{f.n}</bdi></b><small>{f.d ? L("Folder", "مجلد") : bytes(f.s)}<span>{ago(f.m)}</span></small></span></button><IconBtn icon="dots-three" label={L("Options for ", "خيارات ") + f.n} onClick={() => more(f)} /></li>)}</ul>
        {!d.items.length && !up.length && <Empty icon="folder-open" action={<Btn icon="plus" onClick={add}>{L("Add something", "ضيف إشي")}</Btn>}>{L("This folder is empty.", "المجلد فاضي.")}</Empty>}</div>}
    </div>
  );
}
function Name({ value, yes, run }) { const [v, setV] = useState(value), r = useRef(); useEffect(() => { r.current.focus(); const i = value.lastIndexOf("."); r.current.setSelectionRange(0, i > 0 ? i : value.length); }, []); return <form onSubmit={(e) => { e.preventDefault(); if (v.trim() && !/\//.test(v)) { closeSheet(); run(v.trim()); } }}><Field label={L("Name", "الاسم")}><input ref={r} dir="auto" value={v} onInput={(e) => setV(e.currentTarget.value)} autocapitalize="off" autocorrect="off" spellcheck={false} /></Field><Btn type="submit" kind="main" disabled={!v.trim() || /\//.test(v)}>{yes}</Btn></form>; }
function Preview({ f, path }) { return <div class="preview">{IMG.test(f.n) ? <img src={raw(path)} alt={f.n} /> : /\.pdf$/i.test(f.n) ? <a class="btn main" href={raw(path)} target="_blank" rel="noopener">{L("Open the PDF", "افتح الـ PDF")}</a> : /\.(mp3|wav|m4a)$/i.test(f.n) ? <audio controls src={raw(path)} /> : <video controls playsInline src={raw(path)} />}<div class="btns"><a class="btn" href={raw(path, 1)} download={f.n}><Icon n="download-simple" size={18} /><span>{L("Download", "نزّله")}</span></a><Btn icon="chat-circle-dots" onClick={() => { closeSheet(); askClaude(path + "\n"); }}>{L("Show it to Claude", "فرجيه لـ Claude")}</Btn></div></div>; }
function Trash({ back }) {
  const [l, setL] = useState(null), load = () => get("/api/fs/trash").then((r) => setL(r.items)); useEffect(() => { load(); }, []);
  return !l ? <Wait /> : !l.length ? <p class="say">{L("The trash is empty.", "السلة فاضية.")}</p> : <><ul class="flist">{l.map((t) => <li key={t.id}><span class="f"><FileIcon n={t.n} d={t.d} size={26} /><span><b><bdi>{t.n}</bdi></b><small dir="ltr">{t.from}</small></span></span><Btn class="small" onClick={async () => { await act("fs.restore", { id: t.id }, L("It is back", "رجع")); load(); back(); }}>{L("Bring back", "رجّعه")}</Btn></li>)}</ul><footer><Btn kind="danger" onClick={async () => { if (await confirmBox({ title: L("Empty the trash?", "تفضّي السلة؟"), text: L("These files are gone for good.", "هالملفات بتنحذف نهائياً."), yes: L("Delete for good", "احذفهم نهائياً"), danger: true })) act("fs.empty", {}, L("Emptied", "انفضت")); }}>{L("Empty the trash", "فضّي السلة")}</Btn></footer></>;
}
