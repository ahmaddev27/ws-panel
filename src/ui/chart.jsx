// Small charts: one colour, thin marks, a value for every bar under the finger.
import { useEffect, useRef, useState } from "preact/hooks";
import { clock, cx, L } from "./lib.js";
function useWidth(ref) { const [w, set] = useState(300); useEffect(() => { const ro = new ResizeObserver(() => ref.current && set(ref.current.clientWidth || 300)); ro.observe(ref.current); return () => ro.disconnect(); }, []); return w; }
export const dayName = (d, long) => new Date(d + "T12:00:00").toLocaleDateString(L("en-GB", "ar-u-nu-latn"), long ? { weekday: "long", day: "numeric", month: "short" } : { weekday: "short" });

/** Which bar or point is under the mouse or was last tapped. A finger leaves at once, so a tap stays for a while. */
function usePoint() { const [at, set] = useState(-1), t = useRef(); return [at, (i) => { clearTimeout(t.current); set(i); }, (e) => { clearTimeout(t.current); if (e.pointerType === "mouse") set(-1); else t.current = setTimeout(() => set(-1), 3500); }]; }
/** The last seven days are drawn strong, the week before them pale.
    rows: [{d: "2026-12-25", v: 12, bad: 2}]. `bad` is drawn on top, in the colour for failures, with a gap. */
export function Bars({ rows, label, unit, bad }) {
  const ref = useRef(), w = useWidth(ref), [at, setAt, leave] = usePoint(), H = 92, max = Math.max(1, ...rows.map((r) => r.v + (r.bad || 0))), step = w / rows.length, bw = Math.min(16, step - 5), cur = rows[at], h = (v) => (v / max) * (H - 4);
  const move = (e) => { const b = ref.current.getBoundingClientRect(); setAt(Math.max(0, Math.min(rows.length - 1, Math.floor((e.clientX - b.left) / step)))); };
  const bar = (x, y, hh, k) => { const r = Math.min(4, hh / 2, bw / 2); return <path key={k} class={k} d={`M${x} ${y + hh}V${y + r}q0 ${-r} ${r} ${-r}h${bw - 2 * r}q${r} 0 ${r} ${r}V${y + hh}Z`} />; };
  return <figure class="bars" dir="ltr"><div ref={ref}><svg width={w} height={H + 1} role="img" aria-label={label + ": " + rows.map((r) => dayName(r.d) + " " + (r.v + (r.bad || 0))).join(", ")} onPointerMove={move} onPointerDown={move} onPointerLeave={leave}><line x1="0" x2={w} y1={H + 0.5} y2={H + 0.5} class="axis" />{rows.map((r, i) => { const x = i * step + (step - bw) / 2, g = h(r.v), b = h(r.bad || 0); return <g key={r.d} class={cx(at >= 0 ? at !== i && "dim" : i < rows.length - 7 && "old")}>{r.v > 0 && bar(x, H - g, Math.max(2, g), "good")}{r.bad > 0 && bar(x, H - g - Math.max(3, b) - (r.v ? 2 : 0), Math.max(3, b), "fail")}</g>; })}</svg></div>
    <figcaption>{cur ? <span class="tip" dir="auto" style={{ insetInlineStart: 0 }}><b>{dayName(cur.d, true)}</b> {cur.v}{unit ? " " + unit : ""}{bad && cur.bad > 0 ? ", " + cur.bad + " " + bad : ""}</span> : <><span>{dayName(rows[0].d, true)}</span><span>{L("Today", "اليوم")}</span></>}</figcaption></figure>;
}
/** A percentage over a day. rows: [[time, value]] */
export function Trend({ rows, label }) {
  const ref = useRef(), w = useWidth(ref), [at, setAt, leave] = usePoint(), H = 84;
  if (rows.length < 2) return <div ref={ref} class="trend"><p class="say">{L("The line appears after a few minutes.", "الرسم بيطلع بعد كم دقيقة.")}</p></div>;
  const t0 = rows[0][0], t1 = rows[rows.length - 1][0], x = (r) => ((r[0] - t0) / Math.max(1, t1 - t0)) * (w - 4) + 2, y = (r) => H - 2 - (Math.min(100, r[1]) / 100) * (H - 8), top = rows.reduce((a, r) => (r[1] > a[1] ? r : a)), cur = rows[at], line = rows.map((r) => x(r).toFixed(1) + " " + y(r).toFixed(1)).join("L");
  const move = (e) => { const b = ref.current.getBoundingClientRect(), t = t0 + ((e.clientX - b.left) / b.width) * (t1 - t0); let m = 0; rows.forEach((r, i) => { if (Math.abs(r[0] - t) < Math.abs(rows[m][0] - t)) m = i; }); setAt(m); };
  return <figure class="trend"><figcaption><span>{label}</span><small>{cur ? <><b>{cur[1]}%</b> {clock(cur[0])}</> : <>{L("Highest ", "أعلى إشي ")}<b>{top[1]}%</b> {clock(top[0])}</>}</small></figcaption><div ref={ref} dir="ltr"><svg width={w} height={H} role="img" aria-label={`${label}: ${rows[rows.length - 1][1]}%`} onPointerMove={move} onPointerDown={move} onPointerLeave={leave}><line x1="0" x2={w} y1={H - 1.5} y2={H - 1.5} class="axis" /><path class="area" d={`M${x(rows[0])} ${H - 2}L${line}L${x(rows[rows.length - 1])} ${H - 2}Z`} /><path class="line" d={"M" + line} />{cur && <><line x1={x(cur)} x2={x(cur)} y1="0" y2={H} class="cross" /><circle cx={x(cur)} cy={y(cur)} r="4.5" /></>}</svg></div></figure>;
}
export const Gauge = ({ value, label }) => <span class="gauge" role="meter" aria-label={label} aria-valuenow={value} aria-valuemin="0" aria-valuemax="100"><i class={value >= 90 ? "bad" : value >= 75 ? "warn" : ""} style={{ width: Math.max(2, Math.min(100, value)) + "%" }} /></span>;
