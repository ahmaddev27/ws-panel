// A small Markdown reader for Claude's answers. It builds elements, never HTML strings,
// so nothing in a message can become markup or script.
import { copy, dirOf, get, L as tr, openSheet } from "./lib.js";
import { IconBtn } from "./parts.jsx";

const TOKEN = /(`+)([\s\S]+?)\1|\*\*([\s\S]+?)\*\*|__([^_]+?)__|~~([\s\S]+?)~~|\*([^*\s][^*\n]*?)\*(?![\w*])|\[([^\]\n]+)\]\(([^)\s]+)\)|(https?:\/\/[^\s<>"'`]+[^\s<>"'`.,;:!?)\]}،؛])/g;
export const Link = ({ href, children }) => /^https?:\/\//.test(href)
  ? <a href={href} target="_blank" rel="noopener noreferrer" dir="auto">{children}</a> : <span>{children}</span>;

function inline(s) {
  const out = []; let last = 0;
  for (const m of s.matchAll(TOKEN)) {
    if (m.index > last) out.push(s.slice(last, m.index));
    if (m[2] !== undefined) out.push(<code dir="ltr">{m[2].trim() || m[2]}</code>);
    else if (m[3] !== undefined || m[4] !== undefined) out.push(<strong>{inline(m[3] ?? m[4])}</strong>);
    else if (m[5] !== undefined) out.push(<s>{inline(m[5])}</s>);
    else if (m[6] !== undefined) out.push(/[\w*]$/.test(s.slice(0, m.index)) ? m[0] : <em>{inline(m[6])}</em>);
    else if (m[7] !== undefined) out.push(<Link href={m[8]}>{inline(m[7])}</Link>);
    else out.push(<Link href={m[9]}>{m[9].replace(/^https?:\/\//, "").slice(0, 70)}</Link>);
    last = m.index + m[0].length;
  }
  if (last < s.length) out.push(s.slice(last));
  return out;
}

export const Code = ({ text, lang }) => (
  <div class="code" dir="ltr"><div><span>{lang}</span><IconBtn icon="copy" label={tr("Copy", "انسخ")} onClick={() => copy(text)} /></div><pre>{text}</pre></div>
);
export const Diff = ({ text }) => (
  <pre class="diff" dir="ltr">{text.split("\n").map((l, i) => <div key={i} class={l[0] === "+" ? "add" : l[0] === "-" ? "del" : l.startsWith("@@") ? "at" : ""}>{l || " "}</div>)}</pre>
);

const ITEM = /^(\s*)([-*+•]|\d{1,3}[.)])\s+(.*)$/;
function list(lines) {
  const base = ITEM.exec(lines[0])[1].length, items = [];
  for (const l of lines) {
    const m = ITEM.exec(l);
    if (m && m[1].length <= base + 1) items.push({ n: m[2], text: m[3], sub: [] });
    else items[items.length - 1].sub.push(l);
  }
  const num = /\d/.test(items[0].n), L = num ? "ol" : "ul";
  return (
    <L start={num ? parseInt(items[0].n, 10) : undefined} dir={dirOf(lines.join(" "))}>{items.map((it, i) => {
      const t = /^\[([ xX])\]\s+(.*)$/.exec(it.text), at = it.sub.findIndex((l) => ITEM.test(l));
      const more = (at < 0 ? it.sub : it.sub.slice(0, at)).map((l) => l.trim()).filter(Boolean).join(" ");
      return <li key={i} class={t ? "todo" : ""}>{t && <input type="checkbox" disabled checked={t[1] !== " "} />}{inline((t ? t[2] : it.text) + (more ? " " + more : ""))}{at >= 0 && list(it.sub.slice(at))}</li>;
    })}</L>
  );
}
const cells = (l) => l.trim().replace(/^\||\|$/g, "").replace(/\\\|/g, "\u0001").split("|").map((c) => c.trim().replace(/\u0001/g, "|"));

export function Md({ text }) {
  const L = text.replace(/\r/g, "").split("\n"), out = [];
  for (let i = 0; i < L.length;) {
    const l = L[i], fence = /^(\s*)(```+|~~~+)\s*([\w+#.-]*)/.exec(l);
    if (fence) {
      const body = []; i++;
      while (i < L.length && !L[i].trim().startsWith(fence[2])) body.push(L[i++].slice(Math.min(fence[1].length, L[i - 1].search(/\S|$/))));
      i++; out.push(fence[3] === "diff" ? <Diff text={body.join("\n")} /> : <Code lang={fence[3]} text={body.join("\n")} />); continue;
    }
    if (!l.trim()) { i++; continue; }
    const h = /^(#{1,6})\s+(.*?)\s*#*$/.exec(l);
    if (h) { const H = h[1].length < 3 ? "h3" : "h4"; out.push(<H dir={dirOf(h[2])}>{inline(h[2])}</H>); i++; continue; }
    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(l)) { out.push(<hr />); i++; continue; }
    if (/^\s*>/.test(l)) { const q = []; while (i < L.length && /^\s*>/.test(L[i])) q.push(L[i++].replace(/^\s*>\s?/, "")); out.push(<blockquote dir={dirOf(q.join(" "))}><Md text={q.join("\n")} /></blockquote>); continue; }
    if (l.includes("|") && /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(L[i + 1] || "")) {
      const head = cells(l), rows = []; i += 2;
      while (i < L.length && L[i].includes("|") && L[i].trim()) rows.push(cells(L[i++]));
      out.push(<div class="scroll"><table dir={dirOf(head.join(" ") + rows.flat().join(" "))}><thead><tr>{head.map((c) => <th><bdi>{inline(c)}</bdi></th>)}</tr></thead><tbody>{rows.map((r) => <tr>{head.map((_, k) => <td><bdi>{inline(r[k] || "")}</bdi></td>)}</tr>)}</tbody></table></div>); continue;
    }
    if (ITEM.test(l)) {
      const b = [];
      while (i < L.length && (ITEM.test(L[i]) || (/^\s+\S/.test(L[i]) && !/^\s*(```|~~~)/.test(L[i])) || (!L[i].trim() && ITEM.test(L[i + 1] || "")))) { if (L[i].trim()) b.push(L[i]); i++; }
      out.push(list(b)); continue;
    }
    const p = [];
    while (i < L.length && L[i].trim() && !/^\s*(```|~~~|#{1,6}\s|>)/.test(L[i]) && !(p.length && ITEM.test(L[i]))) p.push(L[i++]);
    out.push(<p dir={dirOf(p.join(" "))}>{p.flatMap((x, k) => (k ? [<br />, ...inline(x)] : inline(x)))}</p>);
  }
  return <div class="md">{out}</div>;
}

export async function showDiff(p, f) {
  const r = await get("/api/diff", { p, f }).catch((e) => ({ err: e.message }));
  openSheet({ title: f, wide: true, body: r.err ? <p class="say">{r.err}</p> : <Diff text={r.text || tr("No difference in the text", "ما في فرق بالنص")} /> });
}
