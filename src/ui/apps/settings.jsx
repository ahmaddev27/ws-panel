import { useEffect, useState } from "preact/hooks";
import { acctName, act, ago, ar, clock, closeSheet, confirmBox, count, day, homeApp, keep, L, openSheet, post, refresh, session, setLang, setTheme, store, titleOf, toast, useLoad, useStats, useStore } from "../lib.js";
import { Bar, Btn, Empty, Field, Icon, IconBtn, menu, openApp, Pick, Problem, Wait } from "../parts.jsx";
import { Gauge } from "../chart.jsx";
import { answered, mayOffer, noted, outcome, settles } from "../offer.js";
import { keyLine, lastUse, thisServer, wayIn } from "../devices.js";
import { ghLogin, helper } from "./newproject.jsx";
export const login = async (label, done) => helper(await act("account.login", { label }), acctName(label), { wide: true, note: L("Open the link, approve, then paste the code here.", "افتح الرابط، وافق من حسابك، وبعدين الصق الكود هون."), after: () => { refresh(); if (done) done({ fresh: 1 }); } });
export function Looks() {
  useStore();
  return <><div class="field"><span>{L("Language", "اللغة")}</span><Pick label="Language" value={ar() ? "ar" : "en"} set={(x) => { setLang(x); store.set({ h: "" }); window.WS_DEMO?.relang?.(); refresh(); if (!window.WS_DEMO) post("/api/do", { op: "lang", lang: x }).catch(() => {}); }} options={[["en", "English"], ["ar", "العربية"]]} /></div>
    <div class="field"><span>{L("Theme", "المظهر")}</span><Pick label="Theme" value={keep.get("theme", "")} set={(x) => { setTheme(x); store.set({}); }} options={[["", L("Like my device", "زي جهازي")], ["light", L("Light", "فاتح")], ["dark", L("Dark", "غامق")]]} /></div></>;
}
export const openLooks = () => openSheet({ title: L("Look and language", "الشكل واللغة"), body: <Looks /> });
export function Settings() {
  const { data } = useStore();
  return <><Bar title={L("Settings", "الإعدادات")} /><div class="scroll"><div class="pad"><section><Looks /></section><Accounts /><Github /><Door /><Prompts list={data.prompts} /><section class="btns"><Btn icon="terminal" onClick={async () => helper(await act("shell.open"), L("Server terminal", "طرفية السيرفر"))}>{L("Server terminal", "طرفية السيرفر")}</Btn><Btn icon="sign-out" onClick={signOut}>{L("Sign out", "اطلع")}</Btn></section></div></div></>;
}
async function signOut() {
  try { await session.leave(() => post("/api/logout"), true); } catch { toast(L("Could not sign out. Try again.", "ما قدرت أطلّعك. جرّب مرة ثانية."), true); }
}
function Accounts() {
  const { data, error, load } = useLoad("/api/accounts"), st = useStore().data, { data: s } = useStats();
  const move = (a) => menu(L("Move to ", "انقل لـ ") + acctName(a), [{ t: L("Every project", "كل المشاريع"), d: L("Each comes back to its own conversation", "كل واحد بيرجع لنفس محادثته"), icon: "users-three", go: async () => { for (const p of st.projects) if (p.account !== a) await act("project.set", { p: p.name, set: { account: a } }); toast(L("Moved", "انتقلوا")); } }, ...st.projects.filter((p) => p.account !== a && !p.hidden).map((p) => ({ t: titleOf(p), icon: "folder-simple", go: () => act("project.set", { p: p.name, set: { account: a } }, L("Switching", "عم يبدّل الحساب")) }))]);
  const more = (a) => menu(acctName(a.label), [st.projects.some((p) => p.account !== a.label) && { t: L("Move projects here", "انقل مشاريع لهون"), icon: "folder-simple", go: () => move(a.label) }, !a.token && { t: a.ok ? L("Sign in again", "جدّد الدخول") : L("Sign in", "سجّل دخول"), icon: "sign-in", go: () => login(a.label, load) }, a.label !== "default" && { t: a.token ? L("Change the token", "بدّل التوكن") : L("Use a token instead", "استخدم توكن"), icon: "key", go: () => openSheet({ title: L("Token", "توكن"), body: <Token label={a.label} done={load} /> }) }, a.token && { t: L("Remove the token", "شيل التوكن"), icon: "x-circle", go: async () => { await act("account.untoken", { label: a.label }); load({ fresh: 1 }); } }, a.label !== "default" && { t: L("Remove this account", "احذف الحساب من هون"), icon: "trash", danger: true, go: async () => { await act("account.rm", { label: a.label }); load({ fresh: 1 }); } }]);
  const add = () => openSheet({ title: L("Add a Claude account", "ضيف حساب Claude"), body: <AddAcct done={load} /> });
  return <section><h3>{L("Claude accounts", "حسابات Claude")}</h3>{error && <Problem text={error} retry={load} />}{!data ? !error && <Wait /> : <ul class="rowsl">{data.map((a) => { const n = st.projects.filter((p) => p.account === a.label).length, u = s?.usage?.find((x) => x.label === a.label); return <li key={a.label} class="acct"><button type="button" onClick={() => more(a)}><span><b><bdi>{acctName(a.label)}</bdi>{a.plan && <em>{a.plan}</em>}</b><small>{a.ok ? <><bdi dir="ltr">{a.email || (a.token ? L("token", "توكن") : "")}</bdi>{L(`, ${n} projects`, `، ${n} مشاريع`)}</> : L("Signed out", "مش مسجّل دخول")}</small></span><Icon n="dots-three" size={20} /></button>{u?.five && <div class="limits"><p>{L("5 hours", "5 ساعات")}<Gauge value={u.five.pct} label={L("5 hours", "5 ساعات")} /><b>{Math.round(u.five.pct)}%</b><small>{u.five.reset ? L("resets ", "بيتجدد ") + clock(u.five.reset) : ""}</small></p>{u.week && <p>{L("Week", "الأسبوع")}<Gauge value={u.week.pct} label={L("Week", "الأسبوع")} /><b>{Math.round(u.week.pct)}%</b><small>{u.week.reset ? L("resets in ", "بيتجدد بعد ") + count(Math.max(1, Math.round((u.week.reset - Date.now() / 1000) / 86400)), "day") : ""}</small></p>}</div>}{!a.ok && <Btn class="small" kind="main" onClick={() => login(a.label, load)}>{L("Sign in", "سجّل دخول")}</Btn>}</li>; })}</ul>}<Btn icon="plus" onClick={add}>{L("Add account", "ضيف حساب")}</Btn></section>;
}
function AddAcct({ done }) { const [l, setL] = useState(""); return <form onSubmit={(e) => { e.preventDefault(); login(l.trim(), done); }}><Field label={L("A short name for it", "اسم قصير إله")} hint={L("English letters, like work.", "بالإنجليزي، مثل work.")}><input dir="ltr" value={l} onInput={(e) => setL(e.currentTarget.value.toLowerCase())} placeholder="work" autocapitalize="off" autocorrect="off" /></Field><footer><Btn type="submit" kind="main" disabled={!/^[a-z0-9][a-z0-9_-]{0,23}$/.test(l)}>{L("Go to sign-in", "كمّل للدخول")}</Btn></footer></form>; }
function Token({ label, done }) { const [t, setT] = useState(""); return <form onSubmit={async (e) => { e.preventDefault(); if (await act("account.token", { label, token: t }, L("Saved", "انحفظ"))) { done({ fresh: 1 }); closeSheet(); } }}><p class="say">{L("Run claude setup-token on a computer and paste the result. Token accounts do not show in the Claude phone app.", "شغّل claude setup-token على أي كمبيوتر والصق الناتج. حسابات التوكن ما بتطلع بتطبيق Claude.")}</p><input dir="ltr" type="password" value={t} onInput={(e) => setT(e.currentTarget.value)} autocomplete="off" aria-label="token" /><footer><Btn type="submit" kind="main" disabled={!t.trim()}>{L("Save", "احفظ")}</Btn></footer></form>; }
function Github() { const { data, load } = useLoad("/api/setup"), g = data?.gh; return <section><h3>GitHub</h3>{!data ? <Wait /> : <div class="flatrow"><span><b>{g.ok ? <bdi dir="ltr">{g.login}</bdi> : L("Not connected", "مش مربوط")}</b><small>{g.ok ? L("Clone, push, pull requests, CI and runners", "سحب ورفع و PR و CI و runners") : L("Needed to pull and push your projects", "لازم عشان تسحب وترفع مشاريعك")}</small></span><Btn kind={g.ok ? "" : "main"} class="small" onClick={() => ghLogin(() => load({ fresh: 1 }))}>{g.ok ? L("Change", "بدّله") : L("Connect", "اربط")}</Btn></div>}{data && <div class="flatrow"><span><b>Claude Code</b><small><bdi dir="ltr">{data.claude}</bdi></small></span><Btn class="small" onClick={async () => { await act("claude.update", {}, L("Updating", "عم يتحدّث")); setTimeout(() => load({ fresh: 1 }), 9000); }}>{L("Update", "حدّثه")}</Btn></div>}</section>; }
/** How this panel is reached, and what it takes to get in. */
function Door() {
  const { data: d, load } = useLoad("/api/door");
  if (!d) return <section><h3>{L("Getting in", "الدخول")}</h3><Wait /></section>;
  const can = canPasskey(), here = d.keys.filter((k) => k.here);
  return <><section><h3>{L("Getting in", "الدخول")}</h3>
    <div class="flatrow"><span><b>{L("Face or fingerprint", "البصمة أو Face ID")}</b><small>{here.length ? here.map((k) => k.name).join(L(", ", "، ")) : L("Open the panel without typing a password", "بتفتح اللوحة بدون ما تكتب كلمة سر")}</small></span>{d.keys.length > 0 && <IconBtn icon="dots-three" label={L("Options", "خيارات")} onClick={() => menu(L("Face or fingerprint", "البصمة أو Face ID"), d.keys.map((k) => ({ t: L("Remove ", "شيل ") + k.name, d: keyLine(k, L, day), icon: "trash", danger: true, go: async () => { await act("passkey.rm", { id: k.id }); load(); } })))} />}<Btn class="small" kind={here.length ? "" : "main"} disabled={!can && !window.WS_DEMO} onClick={async () => { if ((await addPasskey()) === "added") load(); }}>{L("Add", "ضيف")}</Btn></div>
    {!can && !window.WS_DEMO && <p class="say small">{L("Works once the panel opens from an https address with a name.", "بتشتغل لما اللوحة تنفتح من عنوان https باسم.")}</p>}
    <div class="flatrow"><span><b>{L("Code from an app", "كود من تطبيق")}</b><small>{d.totp ? L("On: asked after the password", "شغّال: بينطلب بعد كلمة السر") : L("A second step after the password", "خطوة ثانية بعد كلمة السر")}</small></span><Btn class="small" onClick={() => (d.totp ? act("totp.off", {}, L("Turned off", "انطفى")).then(load) : openSheet({ title: L("Code from an app", "كود من تطبيق"), body: <Totp done={load} /> }))}>{d.totp ? L("Turn off", "طفّيه") : L("Set up", "جهّزه")}</Btn></div>
    <div class="flatrow"><span><b>{L("Password", "كلمة السر")}</b><small>{L("Changing it signs out every device", "تغييرها بيطلّع كل الأجهزة")}</small></span><Btn class="small" onClick={() => openSheet({ title: L("Change password", "غيّر كلمة السر"), body: <Password /> })}>{L("Change", "غيّرها")}</Btn></div>
    <div class="flatrow"><span><b>{L("Address", "العنوان")}</b><small dir="ltr">{d.url || location.origin}</small></span><Btn class="small" onClick={() => openSheet({ title: L("Your own address", "عنوان خاص فيك"), body: <Address d={d} /> })}>{L("Change", "غيّره")}</Btn></div></section><Devices list={d.devices} notify={d.notify} load={load} /></>;
}
async function endDevices(params, load) {
  try {
    await post("/api/do", params);
    toast(L("Signed out", "طلع"));
  } catch (e) {
    // a 401 has shown the sign-in form already
    if (e.status !== 401) toast(e.offline ? L("Could not sign out. Try again.", "ما قدرت أطلّعك. جرّب مرة ثانية.") : e.message, true);
  }
  load();
}
async function endOthers(load) {
  const ok = await confirmBox({ title: L("Sign out all the others", "طلّع كل الأجهزة الثانية"), text: L("Every device but this one will have to sign in again.", "كل الأجهزة غير هالجهاز لازم تدخل من جديد."), yes: L("Sign them out", "طلّعهم"), danger: true });
  if (ok) await endDevices({ op: "device.end_others" }, load);
}
function Devices({ list, notify, load }) {
  return <section><h3>{L("Signed-in devices", "الأجهزة الداخلة")}</h3>
    <p class="say small">{L("A device stays signed in while you use it. After 30 days without use, or 90 days in all, it asks you to sign in again.", "الجهاز بيضل داخل طول ما بتستخدمه. بعد 30 يوم بدون استخدام، أو 90 يوم بالمجموع، بيطلب منك تدخل من جديد.")}</p>
    <ul class="rowsl">{list.map((x) => <Device key={x.id} x={x} load={load} />)}</ul>
    {list.length > 1 && <Btn icon="sign-out" onClick={() => endOthers(load)}>{L("Sign out all the others", "طلّع كل الأجهزة الثانية")}</Btn>}
    {!notify && <p class="small"><button type="button" class="linkish" onClick={() => openApp("monitor")}>{L("Connect Telegram in Monitor to hear about every sign-in.", "اربط تيليجرام من المراقبة عشان يوصلك خبر كل دخول.")}</button></p>}</section>;
}
function Device({ x, load }) {
  const name = x.old ? L("Signed in before the update", "داخل من قبل التحديث") : x.name ? <bdi dir="ltr">{x.name}</bdi> : L("Unknown device", "جهاز مش معروف");
  return <li class="flat"><span><b>{name}{x.me && <em>{L("This device", "هالجهاز")}</em>}{x.app && <em>{L("home screen", "الشاشة الرئيسية")}</em>}</b><DeviceFacts x={x} /></span>
    {!x.me && <Btn class="small" onClick={() => endDevices({ op: "device.end", id: x.id }, load)}>{L("Sign out", "طلّعه")}</Btn>}</li>;
}
function DeviceFacts({ x }) {
  if (x.old) return <small>{L(`Out by ${day(x.ends)}.`, `بيطلع يوم ${day(x.ends)}.`)}</small>;
  return <><small>{wayIn(x.how, L)}{!x.me && ". " + lastUse(x.used, Date.now() / 1000, L, ago)}</small>
    <small>{L(`In since ${day(x.at)}.`, `داخل من ${day(x.at)}.`)} {thisServer(x.ip) ? L("this server", "السيرفر نفسه") : <bdi dir="ltr">{x.ip}</bdi>}</small></>;
}
const b64 = (b) => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""), un64 = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
const canPasskey = () => !!window.PublicKeyCredential && window.isSecureContext && !/^[\d.:[\]]+$/.test(location.hostname);
/** Says how it ended: "added", "there" (this device already has a key), "cancelled" or "failed". */
export async function addPasskey(report = (text) => toast(text, true)) {
  if (window.WS_DEMO) { toast(L("On your server this opens Face ID or your fingerprint.", "على سيرفرك هون بتفتح البصمة أو Face ID.")); return noted(keep, "added"); }
  try {
    const o = await post("/api/do", { op: "passkey.start" }), c = await navigator.credentials.create({ publicKey: { challenge: un64(o.challenge), rp: { id: o.rp, name: "Workspace" }, user: { id: un64(o.user), name: o.name, displayName: o.name }, pubKeyCredParams: [{ type: "public-key", alg: -7 }, { type: "public-key", alg: -257 }], excludeCredentials: o.have.map((id) => ({ type: "public-key", id: un64(id) })), authenticatorSelection: { residentKey: "preferred", userVerification: "required" }, timeout: 90000 } });
    const r = c.response, phone = /iPhone|iPad/.test(navigator.userAgent) ? "iPhone" : /Android/.test(navigator.userAgent) ? "Android" : /Mac/.test(navigator.userAgent) ? "Mac" : /Windows/.test(navigator.userAgent) ? "Windows" : L("This device", "هالجهاز");
    await post("/api/do", { op: "passkey.add", id: c.id, client: b64(r.clientDataJSON), auth: b64(r.getAuthenticatorData()), pub: b64(r.getPublicKey()), alg: r.getPublicKeyAlgorithm(), name: phone }); toast(L("Added", "انضافت")); return noted(keep, "added");
  } catch (e) {
    const did = outcome(e.name);
    if (did === "there") toast(L("This device is already added", "هالجهاز مضاف من قبل"), true);
    if (did === "failed") report(e.message);
    return noted(keep, did);
  }
}
/** Shown after a password sign-in. Closing it any way counts as "Not now". */
export function offerPasskey() {
  if (!mayOffer(keep, window.WS_DEMO || canPasskey())) return;
  openSheet({ title: L("Open faster next time", "افتح أسرع المرة الجاي"), body: <Offer />, done: () => answered(keep) });
}
function Offer() {
  const [busy, setBusy] = useState(false), [err, setErr] = useState("");
  const close = () => { answered(keep); closeSheet(); };
  const add = async () => { setBusy(true); setErr(""); if (settles(await addPasskey(setErr))) close(); else setBusy(false); };
  // the message shows inside the sheet: a toast would lie under it
  return <><p class="say">{L("Use Face ID or your fingerprint on this device. No password and no code.", "استخدم البصمة أو Face ID على هالجهاز. بدون كلمة سر وبدون كود.")}</p>{err && <p class="warn" role="alert" dir="auto">{err}</p>}<footer><Btn kind="main" icon="fingerprint" busy={busy} onClick={add}>{L("Add it", "ضيفها")}</Btn><Btn onClick={close}>{L("Not now", "مش هلأ")}</Btn></footer></>;
}
export async function usePasskey() {
  const o = await post("/api/passkey", {}); if (!o.ids.length) throw new Error(L("No device is set up for this yet", "لسا ما في جهاز مضاف"));
  const c = await navigator.credentials.get({ publicKey: { challenge: un64(o.challenge), rpId: o.rp, allowCredentials: o.ids.map((id) => ({ type: "public-key", id: un64(id) })), userVerification: "required", timeout: 90000 } }), r = c.response;
  await post("/api/login", { key: { id: c.id, client: b64(r.clientDataJSON), auth: b64(r.authenticatorData), sig: b64(r.signature) }, app: homeApp() });
  answered(keep); // this device has its key already
}
function Totp({ done }) { const { data } = useLoad("/api/totp"), [c, setC] = useState(""), [codes, setCodes] = useState(null); if (codes) return <><p class="say">{L("Keep these somewhere safe. Each one gets you in once if you lose your phone.", "احفظهم بمكان آمن. كل واحد بيدخّلك مرة إذا ضاع هاتفك.")}</p><pre class="codes" dir="ltr">{codes.join("\n")}</pre><footer><Btn kind="main" onClick={() => { closeSheet(); done(); }}>{L("I saved them", "حفظتهم")}</Btn></footer></>; if (!data) return <Wait />; return <form onSubmit={async (e) => { e.preventDefault(); const r = await act("totp.on", { secret: data.secret, code: c }); if (r) setCodes(r.codes); }}><p class="say">{L("Open this in your authenticator or password app, then type the six digits it shows.", "افتح هالرابط بتطبيق الأكواد أو كلمات السر، وبعدين اكتب الست أرقام.")}</p><div class="btns"><a class="btn" href={data.uri}><Icon n="arrow-square-out" size={18} /><span>{L("Add to my app", "ضيفه لتطبيقي")}</span></a></div><p class="say small">{L("Or type this key: ", "أو اكتب هالمفتاح: ")}<code dir="ltr">{data.secret.replace(/(.{4})/g, "$1 ")}</code></p><Field label={L("Six digits", "الست أرقام")}><input dir="ltr" inputmode="numeric" autocomplete="one-time-code" maxLength="6" value={c} onInput={(e) => setC(e.currentTarget.value.replace(/\D/g, ""))} /></Field><footer><Btn type="submit" kind="main" disabled={c.length !== 6}>{L("Turn on", "شغّله")}</Btn></footer></form>; }
function Address({ d }) {
  const [n, setN] = useState("");
  return <form onSubmit={async (e) => { e.preventDefault(); helper(await act("domain.open", { name: n.trim() }), n.trim() || d.free, { note: L("It may ask for your server password.", "ممكن يطلب كلمة سر السيرفر.") }); }}><p class="say">{L("Open the panel from any browser with an https address. No app needed on your phone.", "افتح اللوحة من أي متصفح بعنوان https، بدون ما تنزّل تطبيق على هاتفك.")}</p><Field label={L("Your domain", "الدومين تبعك")} hint={L(`First point it at ${d.ip} where you bought it. Without one, leave this empty and use the free address ${d.free}.`, `أول إشي وجّهه على ${d.ip} من مكان ما اشتريته. إذا ما عندك، اتركه فاضي واستخدم العنوان المجاني ${d.free}.`)}><input dir="ltr" value={n} onInput={(e) => setN(e.currentTarget.value.toLowerCase())} placeholder={"panel.example.com"} autocapitalize="off" autocorrect="off" /></Field><footer><Btn type="submit" kind="main">{n.trim() ? L("Set it up", "جهّزه") : L("Use the free address", "استخدم المجاني")}</Btn></footer></form>;
}
function Password() {
  const [a, setA] = useState(""), [b, setB] = useState("");
  async function change(e) {
    e.preventDefault();
    try { await session.leave(() => post("/api/do", { op: "password", old: a, new: b })); } catch (x) { if (x.status === 401) session.lost(); else toast(x.message, true); }
  }
  return <form onSubmit={change}><Field label={L("Current", "الحالية")}><input type="password" dir="ltr" autocomplete="current-password" value={a} onInput={(e) => setA(e.currentTarget.value)} /></Field><Field label={L("New", "الجديدة")} hint={L("8 characters or more", "8 خانات أو أكثر")}><input type="password" dir="ltr" autocomplete="new-password" value={b} onInput={(e) => setB(e.currentTarget.value)} /></Field><footer><Btn type="submit" kind="main" disabled={!a || b.length < 8}>{L("Change", "غيّرها")}</Btn></footer></form>;
}
function Prompts({ list }) { const add = () => openSheet({ title: L("Save a prompt", "احفظ أمر"), body: <AddPrompt /> }); return <section><h3>{L("Your prompts", "أوامرك المحفوظة")}</h3>{list.length > 0 ? <ul class="rowsl">{list.map((x) => <li key={x.id} class="flat"><span><b dir="auto">{x.t}</b><small dir="auto">{x.b.slice(0, 90)}</small></span><IconBtn icon="trash" size={17} label={L("Delete ", "احذف ") + x.t} onClick={() => act("prompt.rm", { id: x.id })} /></li>)}</ul> : <p class="say">{L("Things you ask often. They show under the lightning button in every chat.", "إشياء بتطلبها كثير. بتطلع بزر البرق بكل محادثة.")}</p>}<Btn icon="plus" onClick={add}>{L("Save a prompt", "احفظ أمر")}</Btn></section>; }
function AddPrompt() { const [t, setT] = useState(""), [b, setB] = useState(""); return <form onSubmit={async (e) => { e.preventDefault(); if (await act("prompt.add", { t, b }, L("Saved", "انحفظ"))) closeSheet(); }}><Field label={L("Name", "الاسم")}><input dir="auto" value={t} onInput={(e) => setT(e.currentTarget.value)} /></Field><Field label={L("What Claude should do", "شو بدك Claude يعمل")}><textarea rows="6" dir="auto" value={b} onInput={(e) => setB(e.currentTarget.value)} /></Field><footer><Btn type="submit" kind="main" disabled={!t.trim() || !b.trim()}>{L("Save", "احفظ")}</Btn></footer></form>; }
