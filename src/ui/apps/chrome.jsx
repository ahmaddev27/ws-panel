// The shared browser: a real Chrome running on the server. This shows its picture and passes on taps and typing.
import { useEffect, useRef, useState } from "preact/hooks";
import { act, ar, closeSheet, cx, ltr, L, openSheet, shown, sleep, toast, touch, upload } from "../lib.js";
import { askClaude, Bar, Btn, Empty, Icon, IconBtn, menu, openApp, Switch, useArg, Wait } from "../parts.jsx";

const host = (u) => u.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, "");
const mods = (e) => (e.altKey ? 1 : 0) | (e.ctrlKey ? 2 : 0) | (e.metaKey ? 4 : 0) | (e.shiftKey ? 8 : 0);
const fix = (s) => (/^(https?|about|chrome|file|data):/i.test(s) ? s : /^(localhost|127\.|\d+$)/.test(s) ? "http://" + (/^\d+$/.test(s) ? "localhost:" + s : s) : /^[^\s]+\.[a-z]{2,}([/:?#].*)?$/i.test(s) ? "https://" + s : "https://duckduckgo.com/?q=" + encodeURIComponent(s));

function useRemote(on, view, canvas) {
  const [st, setSt] = useState({ tabs: [], cur: "", nav: {}, state: "wait" }), ws = useRef(null), size = useRef("");
  const send = (m) => { if (window.WS_DEMO) return window.WS_DEMO.chrome(m, setSt); if (ws.current?.readyState === 1) ws.current.send(JSON.stringify(m)); };
  useEffect(() => {
    if (!on) return undefined;
    if (window.WS_DEMO) { window.WS_DEMO.chrome({ t: "hello" }, setSt); return undefined; }
    let live = true, wait = 400;
    const open = () => {
      const s = new WebSocket(location.origin.replace(/^http/, "ws") + "/api/chrome/ws?lang=" + (ar() ? "ar" : "en")); s.binaryType = "arraybuffer"; ws.current = s;
      s.onopen = () => { wait = 400; size.current = ""; fit(); };
      s.onmessage = async (e) => {
        if (typeof e.data === "string") { const m = JSON.parse(e.data); if (m.t === "st") setSt((o) => ({ ...o, ...m })); else if (m.t === "note") toast(m.text, m.bad); else if (m.t === "clip") navigator.clipboard?.writeText(m.text).catch(() => {}); else if (m.t === "file") openSheet({ title: L("The page asks for a file", "الصفحة بدها ملف"), body: <Choose many={m.many} send={send} /> }); return; }
        const v = new DataView(e.data), seq = v.getUint32(0);
        try { const img = await createImageBitmap(new Blob([new Uint8Array(e.data, 4)], { type: "image/jpeg" })), c = canvas.current; if (c) { if (c.width !== img.width || c.height !== img.height) { c.width = img.width; c.height = img.height; } c.getContext("2d").drawImage(img, 0, 0); } img.close(); } catch { /* a torn frame: the next one repairs it */ }
        if (s.readyState === 1) s.send(JSON.stringify({ t: "ack", seq }));
      };
      s.onclose = async () => { if (!live) return; setSt((o) => ({ ...o, state: "lost" })); await sleep(wait); wait = Math.min(wait * 2, 8000); await shown(); if (live) open(); };
    };
    const fit = () => { const b = view.current?.getBoundingClientRect(); if (!b?.width) return; const k = Math.round(b.width) + "x" + Math.round(b.height); if (k !== size.current) { size.current = k; send({ t: "size", w: Math.round(b.width), h: Math.round(b.height), dpr: Math.min(2, devicePixelRatio || 1), mobile: touch() && b.width < 700 }); } };
    let timer; const ro = new ResizeObserver(() => { clearTimeout(timer); timer = setTimeout(fit, 200); }); ro.observe(view.current); open();
    return () => { live = false; ro.disconnect(); ws.current?.close(); };
  }, [on]);
  return [st, send];
}
export function Chrome({ p, on, phone }) {
  const view = useRef(), canvas = useRef(), kb = useRef(), [st, send] = useRemote(on, view, canvas), [url, setUrl] = useState(null), [typing, setTyping] = useState(false), [wideSite, setWide] = useState(false), nav = st.nav || {}, last = useRef(null);
  useArg("chrome", (a) => a.url && send({ t: "go", url: fix(a.url) }));
  const at = (e) => { const b = view.current.getBoundingClientRect(); return { x: Math.round(e.clientX - b.left), y: Math.round(e.clientY - b.top) }; };
  const mouse = (k, e) => send({ t: "mouse", k, ...at(e), b: ["left", "middle", "right"][e.button] || "none", bs: e.buttons, n: e.detail || 1, m: mods(e) });
  // fingers: a tap is a click, a drag scrolls
  const down = (e) => { if (e.pointerType === "touch") { last.current = { ...at(e), t: Date.now(), moved: 0 }; view.current.setPointerCapture(e.pointerId); } else { view.current.focus(); mouse("down", e); } };
  const move = (e) => { const l = last.current; if (e.pointerType === "touch") { if (!l) return; const n = at(e), dx = l.x - n.x, dy = l.y - n.y; if (!l.moved && Math.abs(dx) + Math.abs(dy) < 8) return; l.moved = 1; send({ t: "wheel", ...n, dx, dy }); l.x = n.x; l.y = n.y; } else if (Date.now() - (l?.mt || 0) > 30) { last.current = { ...l, mt: Date.now() }; mouse("move", e); } };
  const up = (e) => { const l = last.current; if (e.pointerType === "touch") { last.current = null; if (l && !l.moved) send({ t: "tap", x: l.x, y: l.y, hold: Date.now() - l.t > 550 }); } else mouse("up", e); };
  const key = (e, k) => { if (e.isComposing) return; const c = e.key.toLowerCase(); if ((e.ctrlKey || e.metaKey) && (c === "v" || (k === "down" && c === "k"))) return; e.preventDefault(); e.stopPropagation(); send({ t: "key", k, key: e.key, code: e.code, m: mods(e) }); };
  const live = st.state === "on";
  const more = () => menu(L("Browser", "المتصفح"), [
    ...(st.ports || []).map((x) => ({ t: "localhost:" + x.port, d: x.what, icon: "plugs-connected", go: () => send({ t: "go", url: "http://localhost:" + x.port }) })),
    p.url && { t: L("This project's site", "موقع هالمشروع"), d: host(p.url), icon: "globe-simple", go: () => send({ t: "go", url: p.url }) },
    { t: L("Show this page to Claude", "فرجي Claude هالصفحة"), d: L("Sends a screenshot and the address", "بيبعث صورة الشاشة والرابط"), icon: "chat-circle-dots", go: async () => { const r = await act("chrome.shot", { p: p.name }); if (r) askClaude(L("Look at this page: ", "شوف هالصفحة: ") + (nav.url || "") + "\n" + r.path + "\n"); } },
    phone && { t: wideSite ? L("Phone layout", "عرض الهاتف") : L("Desktop layout", "عرض الكمبيوتر"), icon: wideSite ? "device-mobile" : "desktop", go: () => { setWide(!wideSite); send({ t: "wide", on: !wideSite }); } },
    { t: L("Close the browser", "سكّر المتصفح"), d: L("Frees its memory. Sign-ins stay.", "بيوفّر ذاكرته. تسجيلات الدخول بتضل."), icon: "power", go: () => act("chrome.stop") }]);
  return (
    <div class="chrome">
      <Bar title="" end={<><button type="button" class="ibtn" aria-label={L("Tabs", "التبويبات")} title={L("Tabs", "التبويبات")} onClick={() => menu(L("Tabs", "التبويبات"), [...st.tabs.map((t) => ({ t: t.title || host(t.url) || L("New tab", "تبويب جديد"), d: ltr(host(t.url).slice(0, 60)), icon: t.id === st.cur ? "check" : "globe-simple", go: () => send({ t: "tab", id: t.id }) })), { t: L("New tab", "تبويب جديد"), icon: "plus", go: () => send({ t: "new" }) }, st.tabs.length > 1 && { t: L("Close this tab", "سكّر هالتبويب"), icon: "x", danger: true, go: () => send({ t: "close", id: st.cur }) }])}><i class="tabn">{st.tabs.length || 1}</i></button><IconBtn icon="dots-three" label={L("More", "خيارات")} onClick={more} /></>}>
        <IconBtn icon="arrow-left" flip label={L("Back", "رجوع")} disabled={!nav.back} onClick={() => send({ t: "back" })} />{!phone && <IconBtn icon="arrow-right" flip label={L("Forward", "لقدام")} disabled={!nav.fwd} onClick={() => send({ t: "fwd" })} />}
        <form class="addr" onSubmit={(e) => { e.preventDefault(); if (url?.trim()) send({ t: "go", url: fix(url.trim()) }); setUrl(null); e.currentTarget.querySelector("input").blur(); }}><Icon n={/^https:/.test(nav.url || "") ? "lock-simple" : "globe-simple"} size={15} /><input dir="ltr" value={url ?? (nav.url && nav.url !== "about:blank" ? host(nav.url) : "")} onFocus={(e) => { setUrl(nav.url === "about:blank" ? "" : nav.url || ""); setTimeout(() => e.target.select?.(), 0); }} onInput={(e) => setUrl(e.currentTarget.value)} onBlur={() => setTimeout(() => setUrl(null), 150)} placeholder={L("Address or search", "عنوان أو بحث")} aria-label={L("Address", "العنوان")} inputmode="url" autocapitalize="off" autocorrect="off" spellcheck={false} enterkeyhint="go" /><button type="button" onPointerDown={(e) => e.preventDefault()} onClick={() => send({ t: nav.loading ? "stop" : "reload" })} aria-label={L("Reload", "حدّث")}>{nav.loading ? <span class="spin" /> : <Icon n="arrow-clockwise" size={16} />}</button></form></Bar>
      <div class="view" ref={view} tabIndex="0" role="application" aria-label={L("Web page", "صفحة الويب")} onPointerDown={live ? down : undefined} onPointerMove={live ? move : undefined} onPointerUp={live ? up : undefined} onContextMenu={(e) => e.preventDefault()} onWheel={live ? (e) => send({ t: "wheel", ...at(e), dx: e.deltaX, dy: e.deltaY }) : undefined} onKeyDown={live ? (e) => key(e, "down") : undefined} onKeyUp={live ? (e) => key(e, "up") : undefined} onPaste={(e) => { const s = e.clipboardData.getData("text"); if (s) { e.preventDefault(); send({ t: "text", s }); } }}>
        {window.WS_DEMO ? <div class="webpage" onClick={(e) => { const a = e.target.closest("[data-go]"); if (a) send({ t: "go", url: a.dataset.go }); }} dangerouslySetInnerHTML={{ __html: st.html || "" }} /> : <canvas ref={canvas} hidden={!live} />}
        {st.state === "missing" && <Empty icon="globe-simple" title={L("Chrome is not on the server yet", "كروم لسا مش على السيرفر")} action={<Btn kind="main" icon="download-simple" onClick={() => openApp("store", { tab: "tools", tool: "chrome" })}>{L("Install it", "نزّله")}</Btn>}>{L("One Chrome for all your projects. It stays signed in, and Claude can use it too.", "كروم واحد لكل مشاريعك. بيضل مسجّل دخول، و Claude بيقدر يستخدمه.")}</Empty>}
        {st.state === "off" && <Empty icon="globe-simple" title={L("The browser is closed", "المتصفح مسكّر")} action={<Btn kind="main" icon="play" onClick={() => send({ t: "start" })}>{L("Open it", "افتحه")}</Btn>}>{L("It opens where you left it, with your tabs and sign-ins.", "بيفتح مكان ما وقفت، بتبويباتك وتسجيلات دخولك.")}</Empty>}
        {(st.state === "wait" || st.state === "lost") && <Wait />}
        {st.dialog && <div class="pagebox"><div class="card"><p dir="auto">{st.dialog.text}</p><div class="row"><Btn kind="main" onClick={() => send({ t: "dialog", ok: true })}>OK</Btn>{st.dialog.kind !== "alert" && <Btn onClick={() => send({ t: "dialog", ok: false })}>{L("Cancel", "إلغاء")}</Btn>}</div></div></div>}
      </div>
      {live && touch() && <div class={cx("typebar", typing && "on")}><Btn icon="keyboard" class="small" kind={st.edit && !typing ? "main" : ""} onClick={() => { setTyping(true); kb.current.focus(); }}>{L("Type on the page", "اكتب بالصفحة")}</Btn>
        <textarea ref={kb} rows="1" value="" dir="auto" autocapitalize="off" autocorrect="off" autocomplete="off" spellcheck={false} aria-label={L("Type on the page", "اكتب بالصفحة")} onBlur={() => setTyping(false)} onKeyDown={(e) => { if (/^(Enter|Backspace|Tab|Arrow|Escape)/.test(e.key)) { e.preventDefault(); send({ t: "key", k: "press", key: e.key, code: e.code || e.key, m: 0 }); } }} onBeforeInput={(e) => { if (e.inputType === "deleteContentBackward") { e.preventDefault(); send({ t: "key", k: "press", key: "Backspace", code: "Backspace", m: 0 }); } }} onInput={(e) => { const s = e.currentTarget.value; e.currentTarget.value = ""; if (s) send({ t: "text", s }); }} />
        <Btn class="small" onPointerDown={(e) => e.preventDefault()} onClick={() => send({ t: "key", k: "press", key: "Enter", code: "Enter", m: 0 })}>Enter</Btn></div>}
    </div>
  );
}
/** A site wants a file: take it from this phone or computer, by way of the server's Downloads folder. */
function Choose({ many, send }) {
  const pick = useRef(), [busy, setBusy] = useState(false);
  const go = async (list) => { setBusy(true); try { const paths = []; for (const f of list) paths.push((await upload({ dir: "~/Downloads", n: f.name || "file" }, f)).path); send({ t: "files", paths }); closeSheet(); } catch (e) { toast(e.message, true); setBusy(false); } };
  return <><p class="say">{L("It goes to the server first, then into the page.", "بيطلع على السيرفر أول، وبعدها على الصفحة.")}</p><footer><Btn kind="main" icon="upload-simple" busy={busy} onClick={() => pick.current.click()}>{L("Choose from this device", "اختار من هالجهاز")}</Btn></footer><input ref={pick} type="file" multiple={many} hidden onChange={(e) => e.currentTarget.files.length && go([...e.currentTarget.files])} /></>;
}
