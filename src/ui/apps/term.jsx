import { useState } from "preact/hooks";
import { act, confirmBox, L } from "../lib.js";
import { Bar, Btn, Empty, IconBtn, menu, upProject } from "../parts.jsx";
import { Terminal } from "../term.jsx";
export const winName = (w) => (w === "claude" ? "Claude" : w === "shell" ? L("Shell", "Shell") : w === "runner" ? "Runner" : w.replace(/^claude-/, "Claude ").replace(/^shell-/, "Shell "));
export function Term({ p }) {
  const [w, setW] = useState(p.wins.includes("shell") ? "shell" : "claude"), cur = p.wins.includes(w) ? w : p.wins[0];
  if (!p.wins.length) return <><Bar title={L("Terminal", "الطرفية")} /><Empty icon="terminal" title={L("Nothing is running", "ما في إشي شغّال")} action={<Btn kind="main" icon="play" onClick={() => upProject(p.name)}>{L("Start the project", "شغّل المشروع")}</Btn>}>{L("Its sessions keep running on the server, even when this page is closed.", "الجلسات بتضل شغّالة على السيرفر حتى لو سكّرت الصفحة.")}</Empty></>;
  const add = async (kind) => { const r = await act("window.add", { p: p.name, kind }); if (r) setW(r.w); };
  return <><Bar title={L("Terminal", "الطرفية")} end={<>{/-\d$/.test(cur) && <IconBtn icon="x" label={L("Close this tab", "سكّر هالتبويب")} onClick={async () => { if (await confirmBox({ title: L("Close ", "تسكّر ") + winName(cur) + L("?", "؟"), text: L("Anything running in it stops.", "أي أمر شغّال فيها رح يوقف."), yes: L("Close it", "سكّرها"), danger: true })) act("window.rm", { p: p.name, w: cur }); }} />}<IconBtn icon="plus" label={L("New tab", "تبويب جديد")} onClick={() => menu(L("New tab", "تبويب جديد"), [{ t: L("Shell", "طرفية"), d: L("In the project's folder", "بمجلد المشروع"), icon: "terminal", go: () => add("shell") }, { t: L("Another Claude", "Claude ثاني"), d: L("A separate conversation", "محادثة منفصلة"), icon: "chat-circle-dots", go: () => add("claude") }])} /></>}>
    <div class="tabs">{p.wins.map((x) => <button type="button" key={x} aria-pressed={x === cur} onClick={() => setW(x)}>{winName(x)}{p.states[x] === "ask" && <i />}</button>)}</div></Bar><Terminal key={p.name + cur} p={p.name} w={cur} /></>;
}
