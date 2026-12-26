// The code editor (CodeMirror 6), loaded only when a file is opened.
import { EditorState, Compartment, StateEffect } from "@codemirror/state";
import { EditorView, keymap, lineNumbers, highlightActiveLine, highlightActiveLineGutter, highlightSpecialChars, drawSelection, dropCursor, rectangularSelection } from "@codemirror/view";
import { defaultKeymap, history, historyKeymap, indentWithTab, undo, redo } from "@codemirror/commands";
import { bracketMatching, foldGutter, foldKeymap, HighlightStyle, indentOnInput, StreamLanguage, syntaxHighlighting, indentUnit } from "@codemirror/language";
import { closeBrackets, closeBracketsKeymap, autocompletion, completionKeymap, completeAnyWord } from "@codemirror/autocomplete";
import { highlightSelectionMatches, openSearchPanel, search, searchKeymap } from "@codemirror/search";
import { MergeView, unifiedMergeView } from "@codemirror/merge";
import { tags as t } from "@lezer/highlight";
import { javascript } from "@codemirror/lang-javascript"; import { html } from "@codemirror/lang-html"; import { css } from "@codemirror/lang-css"; import { json } from "@codemirror/lang-json"; import { markdown } from "@codemirror/lang-markdown"; import { python } from "@codemirror/lang-python"; import { php } from "@codemirror/lang-php"; import { sql } from "@codemirror/lang-sql"; import { yaml } from "@codemirror/lang-yaml"; import { xml } from "@codemirror/lang-xml"; import { go } from "@codemirror/lang-go"; import { rust } from "@codemirror/lang-rust"; import { java } from "@codemirror/lang-java"; import { cpp } from "@codemirror/lang-cpp";
import { shell } from "@codemirror/legacy-modes/mode/shell"; import { dockerFile } from "@codemirror/legacy-modes/mode/dockerfile"; import { nginx } from "@codemirror/legacy-modes/mode/nginx"; import { toml } from "@codemirror/legacy-modes/mode/toml"; import { properties } from "@codemirror/legacy-modes/mode/properties"; import { ruby } from "@codemirror/legacy-modes/mode/ruby"; import { csharp, kotlin, dart } from "@codemirror/legacy-modes/mode/clike"; import { swift } from "@codemirror/legacy-modes/mode/swift"; import { lua } from "@codemirror/legacy-modes/mode/lua"; import { diff } from "@codemirror/legacy-modes/mode/diff";

const old = (m) => () => StreamLanguage.define(m);
const EXT = { js: () => javascript({ jsx: true }), mjs: () => javascript(), cjs: () => javascript(), jsx: () => javascript({ jsx: true }), ts: () => javascript({ typescript: true }), tsx: () => javascript({ typescript: true, jsx: true }), vue: html, svelte: html, html, htm: html, css, scss: css, less: css, json, jsonc: json, md: markdown, mdx: markdown, py: python, php: () => php(), sql, yml: yaml, yaml, xml, svg: xml, go, rs: rust, java, c: cpp, h: cpp, cpp, cc: cpp, hpp: cpp, sh: old(shell), bash: old(shell), zsh: old(shell), toml: old(toml), ini: old(properties), env: old(properties), conf: old(nginx), rb: old(ruby), cs: old(csharp), kt: old(kotlin), dart: old(dart), swift: old(swift), lua: old(lua), diff: old(diff), patch: old(diff) };
export function langOf(name) {
  const f = name.split("/").pop().toLowerCase();
  if (/^dockerfile/.test(f)) return StreamLanguage.define(dockerFile);
  if (/^\.env/.test(f)) return StreamLanguage.define(properties);
  if (/^(\.bashrc|\.profile|\.zshrc|makefile)$/.test(f)) return StreamLanguage.define(shell);
  if (/nginx/.test(f)) return StreamLanguage.define(nginx);
  if (f.endsWith(".blade.php")) return html();
  const e = EXT[f.split(".").pop()]; return e ? e() : [];
}
const look = EditorView.theme({
  "&": { height: "100%", backgroundColor: "transparent", color: "var(--ink)", fontSize: "13.5px" }, ".cm-scroller": { fontFamily: "var(--mono)", lineHeight: "1.65", overscrollBehavior: "contain" }, ".cm-content": { padding: "10px 0 40vh", caretColor: "var(--run)" },
  ".cm-gutters": { backgroundColor: "transparent", color: "var(--ink2)", border: "0", opacity: ".7", paddingInlineStart: "6px" }, ".cm-activeLine,.cm-activeLineGutter": { backgroundColor: "color-mix(in srgb,var(--soft) 65%,transparent)" }, ".cm-cursor": { borderLeftColor: "var(--run)", borderLeftWidth: "2px" },
  "&.cm-focused .cm-selectionBackground,.cm-selectionBackground,.cm-content ::selection": { backgroundColor: "color-mix(in srgb,var(--run) 26%,transparent) !important" }, "&.cm-focused": { outline: "0" }, ".cm-matchingBracket": { backgroundColor: "color-mix(in srgb,var(--ok) 28%,transparent) !important" }, ".cm-selectionMatch,.cm-searchMatch": { backgroundColor: "color-mix(in srgb,var(--need) 32%,transparent)" }, ".cm-searchMatch-selected": { backgroundColor: "color-mix(in srgb,var(--need) 62%,transparent)" },
  ".cm-panels": { backgroundColor: "var(--pane)", color: "var(--ink)", borderColor: "var(--line)" }, ".cm-panel.cm-search": { padding: "10px 12px", display: "flex", flexWrap: "wrap", gap: "7px", alignItems: "center", fontFamily: "Geist,Plex,sans-serif" }, ".cm-panel.cm-search br": { display: "none" }, ".cm-panel.cm-search input.cm-textfield": { width: "180px", minHeight: "36px", border: "0", borderRadius: "10px", fontSize: "14px", margin: "0" }, ".cm-panel.cm-search .cm-button": { background: "var(--soft)", border: "0", borderRadius: "10px", padding: "6px 11px", margin: "0", textTransform: "none", fontSize: "13px" }, ".cm-panel.cm-search label": { fontSize: "13px", display: "inline-flex", alignItems: "center", gap: "4px" }, ".cm-panel.cm-search [name=close]": { fontSize: "20px", color: "var(--ink2)", inset: "8px 10px auto auto" },
  ".cm-tooltip": { backgroundColor: "var(--pane)", border: "1px solid var(--line)", borderRadius: "12px", overflow: "hidden", boxShadow: "var(--deep)" }, ".cm-tooltip-autocomplete ul li[aria-selected]": { backgroundColor: "var(--soft2) !important", color: "var(--ink) !important" }, ".cm-foldPlaceholder": { background: "var(--soft)", border: "0", color: "var(--ink2)", padding: "0 6px" },
});
const paint = HighlightStyle.define([
  { tag: [t.keyword, t.modifier, t.operatorKeyword, t.controlKeyword], color: "var(--c-key)" }, { tag: [t.string, t.special(t.string), t.regexp], color: "var(--c-str)" }, { tag: [t.number, t.bool, t.null, t.atom], color: "var(--c-num)" }, { tag: [t.comment, t.meta], color: "var(--c-com)" },
  { tag: [t.function(t.variableName), t.function(t.propertyName), t.labelName], color: "var(--c-fn)" }, { tag: [t.typeName, t.className, t.tagName, t.namespace], color: "var(--c-type)" }, { tag: [t.propertyName, t.attributeName], color: "var(--c-prop)" }, { tag: t.heading, fontWeight: "600", color: "var(--c-key)" }, { tag: t.strong, fontWeight: "600" }, { tag: t.emphasis, fontStyle: "italic" }, { tag: [t.link, t.url], color: "var(--acc)", textDecoration: "underline" }, { tag: t.invalid, color: "var(--bad)" },
]);
// the panel only lets in styles that carry this page's own number
const nonce = EditorView.cspNonce.of(document.querySelector('meta[name="n"]')?.content || "");
export function create(parent, { text, name, change, save, wrap, readonly }) {
  const w = new Compartment(), ro = new Compartment();
  const indent = (/^( {2,8}|\t)\S/m.exec(text) || [, "  "])[1];
  const view = new EditorView({ parent, state: EditorState.create({ doc: text, extensions: [
    nonce, lineNumbers(), highlightActiveLineGutter(), highlightSpecialChars(), history(), foldGutter(), drawSelection(), dropCursor(), EditorState.allowMultipleSelections.of(true), indentOnInput(), bracketMatching(), closeBrackets(), autocompletion({ override: undefined }), rectangularSelection(), highlightActiveLine(), highlightSelectionMatches(), search({ top: true }), indentUnit.of(indent), EditorState.tabSize.of(4),
    EditorState.languageData.of(() => [{ autocomplete: completeAnyWord }]), w.of(wrap ? EditorView.lineWrapping : []), ro.of(EditorState.readOnly.of(!!readonly)), langOf(name), look, syntaxHighlighting(paint),
    keymap.of([{ key: "Mod-s", run: () => { save(); return true; }, preventDefault: true }, indentWithTab, ...closeBracketsKeymap, ...defaultKeymap, ...searchKeymap, ...historyKeymap, ...foldKeymap, ...completionKeymap]),
    EditorView.updateListener.of((u) => { if (u.docChanged) change(u.state.doc); }), EditorView.contentAttributes.of({ autocapitalize: "off", autocorrect: "off", spellcheck: "false", dir: "ltr" }),
  ] }) });
  return {
    view, text: () => view.state.doc.toString(), focus: () => view.focus(), destroy: () => view.destroy(), wrap: (on) => view.dispatch({ effects: w.reconfigure(on ? EditorView.lineWrapping : []) }), find: () => openSearchPanel(view), undo: () => { undo(view); view.focus(); }, redo: () => { redo(view); view.focus(); },
    set: (x) => { const top = view.scrollDOM.scrollTop; view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: x } }); view.scrollDOM.scrollTop = top; },
    insert: (x, back = 0) => { const r = view.state.selection.main, sel = view.state.sliceDoc(r.from, r.to), ins = back ? x.slice(0, x.length - back) + sel + x.slice(x.length - back) : x; view.dispatch({ changes: { from: r.from, to: r.to, insert: ins }, selection: { anchor: r.from + ins.length - (back && !sel ? back : 0) } }); view.focus(); },
    picked: () => { const r = view.state.selection.main; return r.empty ? null : { from: view.state.doc.lineAt(r.from).number, to: view.state.doc.lineAt(r.to).number, text: view.state.sliceDoc(r.from, r.to) }; },
    line: (n) => { const l = view.state.doc.line(Math.max(1, Math.min(n, view.state.doc.lines))); view.dispatch({ selection: { anchor: l.from }, effects: EditorView.scrollIntoView(l.from, { y: "center" }) }); },
    pos: () => { const p = view.state.selection.main.head, l = view.state.doc.lineAt(p); return [l.number, p - l.from + 1]; }, scroll: (v) => (v === undefined ? view.scrollDOM.scrollTop : (view.scrollDOM.scrollTop = v)),
  };
}
/** What differs between two texts: side by side when there is room, one above the other on a phone. */
export function compare(parent, a, b, name) {
  const ext = [nonce, lineNumbers(), EditorState.readOnly.of(true), EditorView.lineWrapping, langOf(name), look, syntaxHighlighting(paint)];
  if (innerWidth < 700) return new EditorView({ parent, state: EditorState.create({ doc: b, extensions: [...ext, unifiedMergeView({ original: a, mergeControls: false, collapseUnchanged: { margin: 2, minSize: 5 } })] }) });
  return new MergeView({ parent, a: { doc: a, extensions: ext }, b: { doc: b, extensions: ext }, collapseUnchanged: { margin: 2, minSize: 5 } });
}
window.WS_CM = { create, compare };
