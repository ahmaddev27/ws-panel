// A live view of a tmux window, drawn as text so that Arabic is shaped and copied properly.
import { Component } from "preact";
import { useEffect, useLayoutEffect, useRef, useState } from "preact/hooks";
import { copy, cx, get, L, post, sleep, toast, useLoop } from "./lib.js";
import { Icon } from "./parts.jsx";
import { Link } from "./md.jsx";

export const RTL = /^[^A-Za-z\u00c0-\u024f\u2500-\u257f]*[\u0590-\u08ff\ufb1d-\ufefc]/;
const cube = (n) => (n < 16 ? null : n > 231 ? `rgb(${[0, 0, 0].fill(8 + (n - 232) * 10)})` : `rgb(${[Math.floor((n - 16) / 36), Math.floor((n - 16) / 6) % 6, (n - 16) % 6].map((v) => (v ? 55 + v * 40 : 0))})`);

/** One line with colour codes -> [{t, cls, style, href}] */
function spans(line) {
  const out = []; let st = {}, href = "", last = 0;
  const push = (t) => { if (t) out.push({ t, st: { ...st }, href }); };
  for (const m of line.matchAll(/\x1b(?:\[([0-9;:]*)m|\]8;[^;]*;([^\x07\x1b]*)(?:\x07|\x1b\\)|\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\-_])/g)) {
    push(line.slice(last, m.index)); last = m.index + m[0].length;
    if (m[2] !== undefined) href = m[2];
    if (m[1] === undefined) continue;
    const c = m[1].replace(/:/g, ";").split(";").map(Number);
    for (let i = 0; i < c.length; i++) {
      const n = c[i];
      if (!n) st = {};
      else if (n === 38 || n === 48) {
        const k = n === 38 ? "fg" : "bg";
        if (c[i + 1] === 5) { st[k] = c[i + 2] < 16 ? c[i + 2] : cube(c[i + 2]); i += 2; } else if (c[i + 1] === 2) { st[k] = `rgb(${c.slice(i + 2, i + 5)})`; i += 4; }
      } else if (n >= 30 && n < 38) st.fg = n - 30; else if (n >= 90 && n < 98) st.fg = n - 82;
      else if (n >= 40 && n < 48) st.bg = n - 40; else if (n >= 100 && n < 108) st.bg = n - 92;
      else if (n === 39) delete st.fg; else if (n === 49) delete st.bg;
      else if (n === 1) st.b = 1; else if (n === 2) st.d = 1; else if (n === 3) st.i = 1; else if (n === 4) st.u = 1; else if (n === 7) st.v = 1; else if (n === 9) st.s = 1;
      else if (n === 22) { delete st.b; delete st.d; } else if (n === 23) delete st.i; else if (n === 24) delete st.u; else if (n === 27) delete st.v; else if (n === 29) delete st.s;
    }
  }
  push(line.slice(last));
  return out;
}
const plain = (l) => spans(l).map((s) => s.t).join("");

function drawLine({ t, cur }) {
  let list = spans(t), col = 0;
  if (cur >= 0) {
    const cut = []; let done = false;
    for (const s of list) {
      if (!done && cur < col + s.t.length) { const k = cur - col; cut.push({ ...s, t: s.t.slice(0, k) }, { ...s, t: s.t[k], cur: 1 }, { ...s, t: s.t.slice(k + 1) }); done = true; } else cut.push(s);
      col += s.t.length;
    }
    if (!done) cut.push({ t: " ".repeat(Math.max(0, cur - col)), st: {} }, { t: " ", st: {}, cur: 1 });
    list = cut.filter((s) => s.t);
  }
  const text = list.map((s) => s.t).join("");
  return (
    <div class={RTL.test(text) ? "rtl" : ""}>{list.map((s, i) => {
      let { fg, bg } = s.st;
      if (s.st.v) [fg, bg] = [bg ?? "inv", fg ?? "fg"];
      const cls = cx(typeof fg === "number" && "f" + fg, fg === "inv" && "finv", typeof bg === "number" && "b" + bg, bg === "fg" && "bfg", s.st.b && "bold", s.st.d && "dim", s.st.i && "it", s.st.u && "ul", s.st.s && "st", s.cur && "cur");
      const style = { ...(typeof fg === "string" && fg !== "inv" ? { color: fg } : {}), ...(typeof bg === "string" && bg !== "fg" ? { background: bg } : {}) };
      const el = cls || style.color || style.background ? <span key={i} class={cls} style={style}>{s.t}</span> : s.t;
      return s.href && /^https?:/.test(s.href) ? <Link key={i} href={s.href}>{el}</Link> : el;
    })}{text ? "" : "\u200b"}</div>
  );
}
class TLine extends Component { // only lines that changed are drawn again
  shouldComponentUpdate(n) { return n.t !== this.props.t || n.cur !== this.props.cur; }
  render(props) { return drawLine(props); }
}

const NAMED = { Enter: "Enter", Backspace: "BSpace", Tab: "Tab", Escape: "Escape", ArrowUp: "Up", ArrowDown: "Down", ArrowLeft: "Left", ArrowRight: "Right", PageUp: "PPage", PageDown: "NPage", Home: "Home", End: "End", Delete: "DC" };

export function Terminal({ p, w, fixed, onGone }) {
  const [v, setV] = useState({ lines: [], base: 0, cur: null, links: [], h: "", secret: false }), [err, setErr] = useState("");
  const box = useRef(), probe = useRef(), live = useRef(null), stick = useRef(true), queue = useRef({ list: [], on: false });
  if (!live.current) live.current = v;

  useLoop(async (on) => {
    const s = live.current;
    let r;
    try { r = await get("/api/pane", { p, w, h: s.h, ...(s.h ? { wait: 1 } : {}) }); } catch (e) {
      if (!on()) return 0;
      if (e.offline) throw e;
      setErr(e.message); if (onGone) onGone(); live.current = { ...s, h: "" }; return 2500;
    }
    if (!on()) return 0;
    setErr("");
    if (r.same) return 60;
    const lines = [...s.lines.slice(r.drop, r.drop + r.keep), ...r.lines];
    const tail = plain(lines[lines.length - 1] || "");
    live.current = { h: r.h, lines, base: r.keep ? s.base + r.drop : s.base + s.lines.length + 1, cur: r.cur, links: r.links, secret: /(password|passphrase|كلمة)[^\n]*:\s*$/i.test(tail) };
    setV(live.current);
    return navigator.connection?.saveData ? 900 : 280;
  }, [p, w]);

  useLayoutEffect(() => { const b = box.current; if (b && stick.current) b.scrollTop = b.scrollHeight; }, [v]);
  useEffect(() => {  // fit the terminal to this screen
    if (fixed) return undefined;
    let last = "", timer;
    const fit = () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        const b = box.current, m = probe.current?.getBoundingClientRect(); if (!b || !m?.width || document.hidden) return;
        const cols = Math.floor((b.clientWidth - 25) / (m.width / 10)), rows = Math.max(24, Math.min(60, Math.floor((b.clientHeight - 20) / m.height)));
        if (cols > 19 && last !== cols + "x" + rows) { last = cols + "x" + rows; post("/api/resize", { p, w, cols, rows }).catch(() => { last = ""; }); }
      }, 260);
    };
    const ro = new ResizeObserver(fit); ro.observe(box.current); fit();
    return () => { clearTimeout(timer); ro.disconnect(); };
  }, [p, w, fixed]);

  async function send(body) { // one request at a time, in order; fast typing travels together
    const q = queue.current, last = q.list[q.list.length - 1];
    stick.current = true;
    if (body.type && last?.type) last.type += body.type; else q.list.push({ ...body });
    if (q.on) return;
    q.on = true;
    while (q.list.length) { try { await post("/api/keys", { p, w, ...q.list.shift() }); } catch (e) { q.list = []; toast(e.message, true); } }
    q.on = false;
  }
  function onKeyDown(e) {
    if (e.isComposing || e.metaKey || (e.ctrlKey && /^[cC]$/.test(e.key) && String(getSelection()))) return;
    let b = null;
    if (e.ctrlKey && !e.altKey && /^[a-zA-Z]$/.test(e.key)) b = { key: "C-" + e.key.toLowerCase() };
    else if (e.key === "Tab" && e.shiftKey) b = { key: "BTab" };
    else if (NAMED[e.key]) b = { key: NAMED[e.key] };
    else if (e.key.length === 1 && !e.ctrlKey) b = { type: e.key };
    if (!b || (b.key === "C-v")) return;
    e.preventDefault(); send(b);
  }
  const code = fixed && plain(v.lines.slice(-40).join("\n")).match(/one-time code:?\s+([A-Z0-9]{4}-[A-Z0-9]{4})\b/);
  return (
    <div class="termwrap">
      <div class={cx("term", (fixed || window.WS_DEMO) && "wrapped")} dir="ltr" ref={box} tabIndex="0" role="log" aria-label={L("Terminal", "الطرفية")} onKeyDown={onKeyDown}
        onPaste={(e) => { const t = e.clipboardData.getData("text"); if (t) { e.preventDefault(); send({ text: t }); } }}
        onScroll={(e) => { const b = e.currentTarget; stick.current = b.scrollHeight - b.scrollTop - b.clientHeight < 40; }}>
        <span class="probe" ref={probe} aria-hidden="true">MMMMMMMMMM</span>
        {v.lines.map((l, i) => <TLine key={v.base + i} t={l} cur={v.cur && v.cur[0] === i ? v.cur[1] : -1} />)}
        {!v.h && !err && <div class="wait"><span class="spin" /></div>}
      </div>
      {err && <p class="gone">{err}</p>}
      {(code || v.links.length > 0) && <div class="links" dir="ltr">{code && <button type="button" onClick={() => copy(code[1])}><Icon n="copy" size={16} /><span dir="auto">{L("Copy", "انسخ")} <bdi>{code[1]}</bdi></span></button>}{v.links.slice(-3).reverse().map((u) => <a key={u} href={u} target="_blank" rel="noopener noreferrer"><Icon n="arrow-square-out" size={16} /><span>{u.replace(/^https?:\/\//, "")}</span></a>)}</div>}
      <Keys send={send} />
      <Line send={send} secret={v.secret} />
    </div>
  );
}

const KEYS = [["Esc", { key: "Escape" }], ["↑", { key: "Up" }], ["↓", { key: "Down" }], ["Enter", { key: "Enter" }], ["Tab", { key: "Tab" }], ["⇧Tab", { key: "BTab" }], ["←", { key: "Left" }], ["→", { key: "Right" }],
  ["Ctrl C", { key: "C-c" }], ["1", { type: "1" }], ["2", { type: "2" }], ["3", { type: "3" }], ["y", { type: "y" }], ["n", { type: "n" }], ["PgUp", { key: "PPage" }], ["PgDn", { key: "NPage" }], ["Ctrl D", { key: "C-d" }], ["⌫", { key: "BSpace" }]];
const Keys = ({ send }) => <div class="keys" dir="ltr" role="toolbar" aria-label={L("Keys", "أزرار الكيبورد")}>{KEYS.map(([t, b]) => <button type="button" key={t} onPointerDown={(e) => e.preventDefault()} onClick={() => send(b)}>{t}</button>)}</div>;

function Line({ send, secret }) {
  const [t, setT] = useState("");
  const go = async (e) => { e.preventDefault(); const x = t; setT(""); await send({ text: x, enter: true }); };
  return (
    <form class="line" onSubmit={go}>
      <input value={t} onInput={(e) => setT(e.currentTarget.value)} type={secret ? "password" : "text"} dir={secret ? "ltr" : "auto"} placeholder={secret ? L("Password (not saved)", "كلمة السر (ما بتنحفظ)") : L("Type a command", "اكتب أمر أو رد")}
        autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck={false} enterkeyhint="send" aria-label={L("Type into the terminal", "إدخال للطرفية")} />
      <button type="submit" class="send" aria-label={L("Send", "ابعث")}><Icon n="arrow-up" /></button>
    </form>
  );
}

/** A helper terminal in a dialog: sign-in, ssh, the server's own shell. */
export function HelperTerm({ p = "@", w, note, wide, after }) {
  const [gone, setGone] = useState(false);
  useEffect(() => () => { if (after) sleep(300).then(after); }, []);
  return <div class="helper">{note && <p class="say">{note}</p>}{gone ? <p class="say">{L("This window was closed.", "النافذة تسكّرت.")}</p> : <Terminal p={p} w={w} fixed={wide} onGone={() => setGone(true)} />}</div>;
}
