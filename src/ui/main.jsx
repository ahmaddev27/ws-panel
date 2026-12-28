// The panel: sign-in, and keeping everything fresh.
import { render } from "preact";
import { useEffect, useState } from "preact/hooks";
import { cx, get, homeApp, L, post, project, refresh, store, titleOf, useLoop, useStore } from "./lib.js";
import { appName, Btn, Field, Icon, SheetHost, Toasts, Wait } from "./parts.jsx";
import { offerPasskey, usePasskey, openLooks } from "./apps/settings.jsx";
import { needs } from "./apps/overview.jsx";
import { Shell } from "./shell.jsx";

function Login() {
  const { out } = useStore();
  const [pw, setPw] = useState(""), [code, setCode] = useState(""), [ask, setAsk] = useState(false), [err, setErr] = useState(""), [busy, setBusy] = useState(false), [how, setHow] = useState({});
  // asked again while the form shows, so the Face ID button comes when the connection does
  useLoop(async () => { try { setHow(await get("/api/hello")); return 60000; } catch { return 3000; } }, []);
  const face = how.passkey && window.PublicKeyCredential && window.isSecureContext;
  async function enter(e) {
    e.preventDefault(); setBusy(true); setErr("");
    try { await post("/api/login", { password: pw, code, app: homeApp() }); await refresh(); if (store.s.auth) offerPasskey(); } catch (x) { if (x.data?.need === "code") setAsk(true); if (!(x.data?.need && !ask)) setErr(x.message); }
    setBusy(false);
  }
  async function touchIt() { setErr(""); setBusy(true); try { await usePasskey(); await refresh(); } catch (x) { if (x.name !== "NotAllowedError") setErr(x.message); } setBusy(false); }
  return <main class="login"><form onSubmit={enter}><h1>{L("Workspace", "مساحة الشغل")}</h1>
    {out && <p class="say" role="status">{L("This device was signed out. Sign in again.", "هالجهاز طلع. ادخل من جديد.")}</p>}
    {face && <><Btn kind="main" icon="fingerprint" busy={busy} onClick={touchIt}>{L("Open with Face ID or fingerprint", "افتح بالبصمة أو Face ID")}</Btn><p class="or">{L("or", "أو")}</p></>}
    <Field label={L("Password", "كلمة السر")}><input type="password" dir="ltr" autocomplete="current-password" autofocus={!face} value={pw} onInput={(e) => setPw(e.currentTarget.value)} aria-invalid={!!err} aria-describedby="lerr" /></Field>
    {ask && <Field label={L("Code from your app", "الكود من تطبيقك")} hint={L("Lost your phone? Type one of the codes you saved. No codes left? On the server run: ws web reset", "ضاع هاتفك؟ اكتب واحد من الأكواد اللي حفظتها. ما ضل معك أكواد؟ شغّل على السيرفر: ws web reset")}><input dir="ltr" autocapitalize="off" autocomplete="one-time-code" autofocus value={code} onInput={(e) => setCode(e.currentTarget.value.trim())} /></Field>}
    <p id="lerr" class="err" aria-live="polite">{err}</p><Btn type="submit" kind={face ? "" : "main"} busy={busy} disabled={!pw || (ask && !code)}>{L("Sign in", "ادخل")}</Btn>
    <button type="button" class="linkish" onClick={openLooks}>{L("العربية", "English")}</button></form></main>;
}
function App() {
  const s = useStore(), { route, data } = s;
  useLoop(async () => { if (store.s.auth !== false) await refresh(); return store.s.auth === false ? 1500 : 3500; }, []);
  useEffect(() => { const p = project(route.p), n = data ? needs(data).filter((x) => x.kind === "ask").length : 0; document.title = (n ? "(" + n + ") " : "") + (p ? titleOf(p) : appName(route.app && !p ? route.app : "overview")); });
  useEffect(() => { // keep the message box above the phone's keyboard
    const v = window.visualViewport; if (!v) return undefined;
    const f = () => { const kb = innerHeight - v.height > 140 || (matchMedia("(pointer:coarse)").matches && /^(INPUT|TEXTAREA)$/.test(document.activeElement?.tagName || "") && v.height < screen.height * 0.72); document.documentElement.style.setProperty("--vh", v.height + "px"); document.body.classList.toggle("kb", kb); window.scrollTo(0, 0); }; f();
    v.addEventListener("resize", f); addEventListener("focusin", () => setTimeout(f, 250)); addEventListener("focusout", () => setTimeout(f, 60)); return () => v.removeEventListener("resize", f);
  }, []);
  if (s.auth === false) return <><Login /><SheetHost /><Toasts /></>;
  if (!data) return <main class="login">{s.offline ? <p>{L("No connection to the server. Trying again…", "ما في اتصال بالسيرفر. عم أجرّب من جديد…")}</p> : <Wait />}</main>;
  return <div class={cx("root", (window.WS_DEMO || s.offline) && "striped")}>{s.offline ? <p class="strip" role="status">{L("Connection lost. Trying again…", "انقطع الاتصال. عم أجرّب من جديد…")}</p> : window.WS_DEMO && <p class="strip">{L("Demo with made-up data. Press anything.", "نسخة تجريبية ببيانات وهمية. اضغط على راحتك.")}<button type="button" onClick={openLooks}>{L("العربية", "English")}</button></p>}<Shell key={s.lang} /><SheetHost /><Toasts /></div>;
}
render(<App />, document.getElementById("app"));
