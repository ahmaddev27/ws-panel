# Sign-in and remembered devices

Status: draft for the owner's review, 2026-12-26, revised after an independent review of the first draft. Milestone: M5 in
[MILESTONES.md](../../MILESTONES.md). Line numbers are those of `src/ws.py` in version 2.0 (commit `a68ee91`) unless
another file is named.

## The question and the short answer

The owner asked: how do I sign in to the panel, should a code be sent to my e-mail, and how does the panel remember my phone
so that I do not need a code every time?

- **No code by e-mail.** Face ID or fingerprint (a passkey) is the daily way in: one touch, no password and no code. It
  exists today. The password together with the code from an authenticator app is the spare way in. It exists today too.
- **The phone is remembered by its session.** Today a device is signed out exactly 30 days after it signed in, whatever you
  do. New: a device stays signed in while you use it. It is signed out after 30 days without use, and after 90 days in any
  case. Then one touch of Face ID signs it in again.
- **New around it:** a list of signed-in devices with a "Sign out" for each, a message on Telegram at every sign-in, one
  command over SSH for the day the phone is lost, and a warning that stays for as long as the password alone opens the panel.

What you can do today, before any of this is built: in Settings > Getting in, add Face ID on your phone, set up "Code from
an app" and keep the six spare codes somewhere that is not the phone; in Monitor, connect Telegram.

## Why not a code by e-mail

1. The panel cannot send mail. It would need a mail account, and the password of that account would lie on the server that
   also runs the live site, readable by every signed-in session.
2. Mail from a VPS is often late or lands in spam. On that day you are locked out.
3. The mailbox would become a key to a shell on the live server. It is usually on the same phone as the panel.
4. A code can be passed on by a page that imitates the panel. A passkey cannot: the browser signs for the real address only
   (`key_check`, 4588-4590).
5. On a phone it is the slowest way in: leave the panel, open the mail, wait, copy, come back.

A code sent on Telegram has the same limits as 3 and 4, but it needs no new account. It is left out of this version and
listed under [Decisions for the owner](#decisions-for-the-owner).

## How sign-in works today

Read from the code and checked by independent reviewers. Nothing here was measured on a running panel.

| Topic | Today | Where |
|---|---|---|
| Password | scrypt, 16-byte salt, at least 8 characters. Changing it signs every device out. | 4437-4456 |
| Session | A random token in the cookie `ws_s`. `panel.json["sessions"]` maps the SHA-256 of the token to an expiry time. Fixed 30 days from sign-in; nothing extends it. | 4722-4730, 5318-5321 |
| Cookie | `Path=/; Max-Age=30 days; HttpOnly; SameSite=Strict`, and `Secure` over https. | 5323-5324 |
| What is known about a device | Nothing: no name, no start, no last use. The only trace of a sign-in is `seen`, the last 30 addresses. | 4751-4757 |
| Face ID or fingerprint | A passkey signs in alone: no password and no code. Keys belong to the host name they were made under. | 4474-4634, 5540-5541 |
| Code from an app | TOTP, six digits, with six spare codes that each work once. Asked only after a password, never after a passkey. | 4637-4684, 5546-5552 |
| Password alone | Signs in unless the code from an app is on, also when a passkey exists. | 5543-5546 |
| Wrong attempts | Counted for each address: from the fifth, a wait of 30 seconds that doubles up to an hour. Above 100 wrong attempts in an hour, only addresses that signed in before may try. In the panel's memory only. | 4732-4749 |
| The warning | "Your panel is on the internet with only a password" shows only while there is neither a passkey nor a code. | 2532-2536 |
| Alerts | None for a sign-in, a wrong attempt, or a change of the ways in. | 2400-2411, 5522-5558 |
| Ending a session | "Sign out" on the device itself, a password change (all devices), or the 30 days. No way to end one other device. | 5491-5493, 4447 |
| From SSH | `ws web passwd` sets a new password and signs everyone out. It leaves passkeys and the code from an app. | 6053-6058 |
| The page | `Login` in `src/ui/main.jsx:10-26`; "Getting in" is `Door` in `src/ui/apps/settings.jsx:28-38`. | |

## What is wrong or missing

1. **A device that is used daily is signed out in the middle of work** when its 30 days end. The page shows the sign-in form
   with no word about why (`src/ui/lib.js:32`). The new limits make this rare; they do not remove it (see
   [Not doing](#not-doing)).
2. **Nothing shows which devices are signed in, and one device cannot be signed out.** After a lost phone the only cure is a
   password change, which signs out every device.
3. **The warning goes quiet too early.** With a passkey and no code from an app, the password alone still signs in
   (5543-5546), but the warning is gone (2534). `test/door1.py:30` even expects that.
4. **Nobody is told about a sign-in.**
5. **No way back over SSH when the phone and the spare codes are both lost.** `ws web passwd` leaves the code from an app
   on, so the password door stays shut, and a lost phone's passkey stays valid.
6. **An open Browser screen is checked only when it opens** (5357-5361, 3412-3432). Ending a session does not close it.
7. **"Sign out" shows the sign-in form even when the request never reached the server** (`src/ui/apps/settings.jsx:15`).
   On a weak connection the device stays signed in while the page says it is out.
8. **Wrong codes are counted for each address only**, and the limits on wrong attempts also stand in the way of a valid
   passkey. Details are in the private advisories named under [Issues](#issues).
9. **A wait after wrong attempts outlives a password change made over SSH.** The counters are in the panel's memory
   (4715-4716) and `ws web passwd` runs in another process. Only `ws web restart` clears them today.

## Decisions

| # | Decision | Why |
|---|---|---|
| D1 | No code by e-mail, no code by SMS. | See above. |
| D2 | A device is remembered by its session, not by a second "trusted device" cookie that lets the password skip the code. | A second long-lived secret on the device would only weaken the spare way in. A session that renews, plus a passkey, already means "no code on my own phone". |
| D3 | A session ends after 30 days without use and after 90 days in any case. | A phone opened once a month never asks again for three months. The 90 days bound how long a copied cookie can be kept alive. |
| D4 | "Use" is any signed-in request. | The page stops asking while it is hidden (`useLoop`, `src/ui/lib.js:108-123`), so a locked phone or a background tab is not use. No new header and no new page logic. A window left visible on a desk counts as use; the 90 days end it. |
| D5 | The session map keeps its shape. New data goes under a new key, `devices`. | Version 2.0 compares each value in `sessions` with a number (4726, 5320-5321). Anything else there would answer 500 to every request after going back to 2.0. |
| D6 | A message at every sign-in, not only from a "new" device. | With sessions that last weeks, a sign-in is rare. Telling new from known needs a fingerprint that can be copied. |
| D7 | The password alone keeps working until the owner turns on the code from an app. The warning stays until then. | An update must never lock the owner out of his own panel. |
| D8 | Nothing in the page asks for the password or Face ID again before a change. | A signed-in page has a terminal as the user who owns `~/.ws/panel.json`. A second question would only look safe. |
| D9 | The way back is a command over SSH, not something in the page. | Whoever can run it already has the server. |
| D10 | A sign-in on someone else's device ends after 12 hours and is never renewed. | The owner may forget to sign out there. Only a limit that the server keeps can be promised. |
| D11 | Waits and counts for wrong attempts belong to the password they were counted against. | A new password is a new start. Without this, the way back over SSH can answer "wait" to the right new password. |

## Design

### Session lifetime

Constants next to `SESSION_DAYS` (4425):

| Name | Value | Meaning |
|---|---|---|
| `SESSION_DAYS` | 30 (unchanged) | days without use |
| `SESSION_MAX_DAYS` | 90 | days from sign-in, never extended |
| `USED_EVERY` | 3600 | seconds between two writes of `used` for one device |
| `MAX_DEVICES` | 20 | signed-in devices |
| `GUEST_HOURS` | 12 | a sign-in with "Not my device" |

- At sign-in: `sessions[id] = now + 30 days`.
- At a signed-in request: `Handler.authed` (5318-5321) keeps its one read of `panel.json`. From that same read it takes the
  device's record, and when the record's `used` is more than `USED_EVERY` old it calls a new `PanelState.touch(id, ip)`.
- `touch` never fails a request and never makes one wait. It takes `locked("panel", wait=False)` and gives up when the lock
  is busy; a later request tries again. Under the lock it reads the file again and writes only when the session is still
  there and not expired, has a record, and `used` is still older than `USED_EVERY`. Then it sets `used = now`, `ip`, and,
  unless the record is marked `guest`, `sessions[id] = min(now + 30 days, at + 90 days)`. An `OSError` is swallowed. The
  result is at most one write of `panel.json` for each device in an hour, although an open page asks every few seconds.
- The 90 days are written into the stored expiry itself, so version 2.0 honours them too after going back to it.
- The cookie keeps its name and its flags. The server sets it once, at sign-in, with a `Max-Age` of 90 days, and does not
  set it again when the session is renewed: the server alone decides when the session ends.
- A session made by version 2.0 has no device record. It is accepted until its stored expiry, never renewed, and `touch` is
  not called for it.
- `MAX_DEVICES` is applied in `new_session` only: when more than 20 sessions are live after the new one was added, the one
  used longest ago goes. A session without a record is ranked by its sign-in time, which is its expiry minus 30 days.

### What is stored

`~/.ws/panel.json`, written as today with `write_json` (0600) under `locked("panel")`.

```json
{
  "sessions": {"<sha256 of the token>": 1790000000.0},
  "devices": {
    "<sha256 of the token>": {
      "name": "iPhone · Safari", "app": false, "how": "key",
      "at": 1787400000.0, "used": 1787486400.0, "ip": "203.0.113.9"
    }
  }
}
```

- `how` is `key` (Face ID or fingerprint), `pw` (password) or `code` (password and code).
- `app` is true when the page runs from the home screen. A phone keeps separate cookies for its browser and for the
  home-screen app, so the same phone can be in the list twice; this flag tells the two rows apart.
- `at` is the time of the sign-in. `used` and `ip` are the time and the address of the sign-in, and afterwards of the last
  renewal.
- `guest: true` marks a [sign-in on someone else's device](#a-sign-in-on-someone-elses-device).
- Only hashes of tokens are stored, as today. The page gets the first 12 hex characters of a hash as the device's `id`.
- Records without a live session, and sessions past their expiry, are dropped whenever `new_session` or `touch` writes the
  file. Reading the list leaves them out without writing. Today expired entries go only at the next sign-in (4726).
- Every writer of `panel.json` goes through one small `save_panel(c)`, which calls `write_json(PANEL_CFG, c, sync=True)`;
  `write_private` (196-201) gets a `sync` flag that calls `os.fsync` before `os.replace`. The file is now written about once
  an hour for each device, and a file torn by a power cut would be read as empty: no password, no address, no port.

The session store is as private as the panel's Unix user and no more. Every project script and every Claude session runs
as that user and can read or write this file. The design does not claim to protect against code that already runs there.

### Old and new code on the same file

| Case | What happens |
|---|---|
| New code, file written by 2.0 | Old sessions work until their expiry, are not renewed, and are listed as "Signed in before the update". |
| 2.0, file written by the new code | `sessions` holds numbers only, so every device stays signed in until its number. `devices` is carried along untouched, because every writer reads the whole file and writes it back. No renewal, no list, no alerts. |
| 2.0 changes the password | It empties `sessions` only (4447). The new code treats a device record without a session as gone and drops it. |
| 2.0 signs a device in | A session without a record: handled as in the first row. |

The cookie keeps the name `ws_s`, so neither an update nor going back to 2.0 signs a device out.

### Device name

A new `device_name(ua)` makes the name on the server from the `User-Agent` header, out of fixed words only. In each of the
two lists the first test that matches wins; the order matters, because an iPhone also says "Mac OS X", an Android phone also
says "Linux", and Edge and Chrome also say "Safari".

| Part | Tests, in this order |
|---|---|
| Device | `iPhone` gives iPhone; `iPad` gives iPad; `Android` gives Android; `Windows` gives Windows; `Macintosh` or `Mac OS X` gives Mac; `Linux` or `X11` gives Linux |
| Browser | `Edg` gives Edge; `Firefox` or `FxiOS` gives Firefox; `Chrome` or `CriOS` gives Chrome; `Safari` gives Safari |

The two words are joined as "iPhone · Safari"; one word stands alone when only one matched. Nothing matched gives an empty
name, shown as "Unknown device". An iPad that asks for desktop pages calls itself a Mac. The header itself is never stored,
shown or sent to Telegram, because the visitor chooses it. The name is a label, not evidence: the list also shows the
address and the times. No renaming.

### A sign-in on someone else's device

The sign-in form gets a box "Not my device". Both ways of signing in send it (`guest: true`).

- `sessions[id] = now + GUEST_HOURS`, and the record gets `guest: true`.
- `touch` updates `used` and `ip` for such a session but never moves its expiry.
- The cookie is sent without `Max-Age` (`Handler.cookie(value, age)` leaves the attribute out when `age` is `None`), so many
  browsers drop it when they close. This is an extra and is not promised in the text: phone browsers are rarely closed, and
  desktop browsers bring such cookies back when they reopen their tabs. The 12 hours are what the panel keeps.
- Version 2.0 honours the stored number after going back to it.
- The page keeps no "was signed in" mark for it and does not offer Face ID after it.
- The row in the list and the sign-in alert carry a mark, so the owner recognises it.

### Ending a session

| Way | Ends |
|---|---|
| "Sign out" on the device (`POST /api/logout`) | that device |
| "Sign out" next to a device in the list (`device.end`) | that device |
| "Sign out all the others" (`device.end_others`) | every device but the one that asked |
| A password change, in the page or with `ws web passwd` | every device, as today |
| `ws web signout` over SSH | every device; nothing else changes |
| `ws web reset` over SSH | every device, and every way in but the new password |
| 30 days without use, or 90 days in all | that device |
| 12 hours after a "Not my device" sign-in | that device |

- `end_session` (4759-4763) and `set_password` (4447) also drop the device records.
- The page shows the sign-in form only when `/api/logout` answered 200 or 401. On anything else the device stays signed in
  and the page says so.
- **The Browser screen.** `Handler.viewer` (5459-5465) gives the `Viewer` the id of its session: `Viewer(wire, sid)` with
  `token_id(self.token())`. `Viewer.serve` (3412-3432) starts one more small thread that reads `panel.json` every 10 seconds
  and calls `self.wire.close()` (3035-3039) when `sessions[sid]` is missing or past; `serve` then ends through its own
  `finally`. The check reads the file, because `ws web passwd`, `ws web signout` and `ws web reset` run in another process.
  It does not renew the session. In the page, the Browser screen reopens its socket today even while the page is hidden
  (`src/ui/apps/chrome.jsx:26`); it now waits until the page is visible, or a hidden tab would count as use (D4).
- Uploads and downloads that are already running finish. tmux windows, jobs and Claude sessions do not belong to a session
  and are not touched.

### Requests and answers

| Request | Change |
|---|---|
| `POST /api/login` | Takes `app` (bool) and `guest` (bool) next to `password`, `code` or `key`. Version 2.0 ignores unknown fields. Answer unchanged: `200 {}` with the cookie, now with a `Max-Age` of 90 days, or none for a 12-hour sign-in. While the password is off (see [Wrong codes](#wrong-codes)) the answer is `429 {"error": …, "off": <seconds left>}`. |
| any signed-in request | May renew the session, as described above. No change in the answer. |
| `GET /api/door` | Adds `devices: [{id, name, app, how, at, used, ends, ip, guest, me, old}]`, this device first, then by last use. `me` marks the caller's own session; `old` marks a session without a record. Adds `notify`: true when an alert can reach the owner (a Telegram chat is connected, or `~/.ws/notify` can be run). `keys` now lists every key, not only those of this address, and each key gains `at` (when it was added; version 2.0 stores it already, 4619) and `here` (true when its `rp` is the host name of this request: only such a key signs in here). `api_door(host, me)` gets the caller's session id (call at 5368). |
| `POST /api/do {op: "device.end", id}` | Ends the one session whose hash starts with `id`. `400` when `id` is not 12 hex characters, and `400` with `Err("That device is already signed out", "الجهاز طالع من قبل")` when nothing matches. With the caller's own id it ends this device like `/api/logout`. |
| `POST /api/do {op: "device.end_others"}` | Ends every session but the caller's. `api_do(d, host, me)` gets the caller's session id (call at 5495). |
| `GET /api/hello` | Unchanged. It must keep `passkey`: `ws domain` waits for that key (4351-4352). |

`Err` never gets a `code` attribute: the request handler reads it as the HTTP status.

`PanelState.new_session(device, proof)` (4722-4730) writes the session and its record in one write. `device` is the record
without its times. `proof` is what the attempt was checked against: the password's salt, or the id of the key. Under the
lock the file must still hold it; otherwise the sign-in is refused with the text of `NOT_YOU` (4577). A sign-in that was
checked just before `ws web reset` therefore cannot make a session after it.

A change of address ends no session and removes no key. The device list is not filtered by host name: it shows every
session. Keys with `here: false` are listed so that they can be removed.

`src/demo/demo.js` follows in the same change: `devices` (with `ip`), `notify`, and `at` and `here` on each key in the door
object (line 125); a case for `device.end` and for `device.end_others` (line 176); six spare codes where it gives four
today; and `/api/login`, which is driven by the demo's own state so that every state of the sign-in form can be seen: it
answers 403 with `need: "code"` while the demo's code from an app is on and no code came, accepts any six digits but
`000000`, and answers 429 with `off` after five wrong codes. `/api/hello` stays without `passkey` in the demo, because
`usePasskey` reads `ids` from `/api/passkey` (`src/ui/apps/settings.jsx:49`).

### The page

Texts are proposals. The owner reads the Arabic on his phone before a change is merged.

| Where | English | Arabic |
|---|---|---|
| Sign-in, after the device was signed out | This device was signed out. Sign in again. | هالجهاز طلع. ادخل من جديد. |
| Sign-in, hint under the code field | Lost your phone? Type one of the codes you saved. No codes left? On the server run: ws web reset | ضاع هاتفك؟ اكتب واحد من الأكواد اللي حفظتها. ما ضل معك أكواد؟ شغّل على السيرفر: ws web reset |
| Sign-in, while the password is off | Too many wrong codes. The password is off for 45 min. | أكواد غلط كثير. كلمة السر موقّفة 45 دقيقة. |
| The same, second sentence, when Face ID can be used here | Open with Face ID or fingerprint, or type one of the codes you saved. | افتح بالبصمة أو Face ID، أو اكتب واحد من الأكواد اللي حفظتها. |
| The same, second sentence, when it cannot | Type one of the codes you saved, or on the server run: ws web passwd | اكتب واحد من الأكواد اللي حفظتها، أو شغّل على السيرفر: ws web passwd |
| Sign-in, the 12-hour box and its hint | Not my device · Signs out after 12 hours. Sign out yourself when you finish. | مش جهازي · بيطلع لحاله بعد 12 ساعة. اطلع إنت لما تخلّص. |
| Sheet after a password sign-in | Open faster next time · Use Face ID or your fingerprint on this device. No password and no code. · Add it · Not now | افتح أسرع المرة الجاي · استخدم البصمة أو Face ID على هالجهاز. بدون كلمة سر وبدون كود. · ضيفها · مش هلأ |
| Getting in, heading of the list | Signed-in devices | الأجهزة الداخلة |
| Getting in, line under the heading | A device stays signed in while you use it. After 30 days without use, or 90 days in all, it asks you to sign in again. | الجهاز بيضل داخل طول ما بتستخدمه. بعد 30 يوم بدون استخدام، أو 90 يوم بالمجموع، بيطلب منك تدخل من جديد. |
| A row: marks next to the name | This device · home screen | هالجهاز · الشاشة الرئيسية |
| A row: names without a device | Unknown device · Signed in before the update | جهاز مش معروف · داخل من قبل التحديث |
| A row: the way in | with Face ID or fingerprint · with the password · with the password and a code | بالبصمة أو Face ID · بكلمة السر · بكلمة السر وكود |
| A row: the last use | Used in the last hour · Used 2 hours ago | انستخدم بآخر ساعة · انستخدم قبل ساعتين |
| A row: the start, and the server's own address | In since 3 Dec. · this server | داخل من 3 ديسمبر. · السيرفر نفسه |
| A row of a session from before the update | Out by 14 Jan. | بيطلع يوم 14 يناير. |
| A row of a 12-hour sign-in | Not your device. Out by 21:40. | مش جهازك. بيطلع الساعة 9:40 م. |
| Buttons and their answer | Sign out · Sign out all the others · Signed out | طلّعه · طلّع كل الأجهزة الثانية · طلع |
| The question before "Sign out all the others" | Sign out all the others · Every device but this one will have to sign in again. · Sign them out | طلّع كل الأجهزة الثانية · كل الأجهزة غير هالجهاز لازم تدخل من جديد. · طلّعهم |
| When "Sign out" could not reach the server | Could not sign out. Try again. | ما قدرت أطلّعك. جرّب مرة ثانية. |
| Under the list, when no alert can reach the owner | Connect Telegram in Monitor to hear about every sign-in. | اربط تيليجرام من المراقبة عشان يوصلك خبر كل دخول. |
| The key menu, second line of an entry | Added 3 May · Added 3 May. From an earlier address: it does not work here. | انضافت 3 مايو · انضافت 3 مايو. من عنوان قديم: ما بتشتغل هون. |
| Overview, the warning | The password alone still opens your panel. Turn on the code from an app. | كلمة السر لحالها لسا بتفتح لوحتك. شغّل «كود من تطبيق». |

Two Arabic lines have a second wording for the owner's ear: the heading can be "الأجهزة اللي داخلة", and the button was
first "طلّع كل الباقي".

**The device list**

- No new component and no new CSS class: `ul.rowsl` with `li.flat` rows, as the saved prompts have. Class names are global
  and have collided before.
- A row is `li.flat` with a `span` and, for every row but this device, a `Btn class="small"` "Sign out". In the `span`: `b`
  holds the name in `<bdi>` and at most two `em` marks ("This device", "home screen"; `.rowsl b em` draws them as chips
  already). Then one `small` for each fact line, because `.rowsl small` is cut after two lines (`src/ui/os.css:52`): first
  the way in and the last use; second the start and the address; third, for a 12-hour sign-in only, its end.
- `used` is written at most once an hour, so the true last use lies up to an hour after it. When `used` is under an hour old
  the row says "Used in the last hour"; older than that, `ago()` counts in hours and days. The row marked "This device"
  shows no last use.
- A name and an address are wrapped in `<bdi dir="ltr">`. Days come from a new `day(t)` next to `clock()` in
  `src/ui/lib.js`, with the same locales ("3 Dec", "3 ديسمبر"); times come from `clock()`.
- "Sign out" on a row asks nothing and answers with the toast. "Sign out all the others" asks with `confirmBox`; it is
  hidden when this device is the only one. "This device" has no button in the list: "Sign out" is at the end of Settings,
  as today.
- The small line of "Face or fingerprint" and the colour of "Add" count only keys with `here`. The menu lists every key;
  each entry has a second line with the day it was added, and for a key of an earlier address the reason it is listed.
- The line under the list is a `linkish` button that opens Monitor. It shows while `notify` is false.

**The sign-in form**

- Both sign-in calls send `app`: `Login.enter` (`src/ui/main.jsx:16`) and `usePasskey` (`src/ui/apps/settings.jsx:48-52`).
  It is `matchMedia("(display-mode: standalone)").matches || navigator.standalone === true`. They send `guest` when the box
  is ticked.
- The form may be taller than the screen. `.login` (`src/ui/os.css:50`) gets `overflow-y:auto`, and its child is centred
  with `margin:auto` in place of `place-items:center`: a form that does not fit then starts at the top and can be scrolled,
  and the "No connection" line, which uses the same class (`src/ui/main.jsx:37`), stays centred. No new class.
- The form asks `/api/hello` again while it shows: with `useLoop`, 3 seconds after a failure and 60 seconds after an answer.
  The Face ID button then appears when the connection comes back, and goes after `ws web reset`. Today it asks once
  (`src/ui/main.jsx:12`).
- While the password is off, the form builds the line itself from `off`, with `span()` (`src/ui/lib.js:142`), which prints
  minutes, hours and days in both languages. It picks the second sentence by whether the Face ID button shows, and it shows
  the code field, so that a spare code can be typed.

**A page that loses its session**

- The page sets a mark in `keep` whenever a refresh succeeds, unless the sign-in was a 12-hour one.
- When a 401 arrives: if `store.s.auth` was `true`, the page closes the open sheet, so that nothing stays readable above
  the sign-in form. If the mark is set, the form shows "This device was signed out. Sign in again." as `p.say`, not in the
  red `p.err`, and the mark is cleared.
- "Sign out" on the device and a password change made on it clear the mark before the form shows.
- A 401 while the sign-in form is already showing changes nothing. This matters: the sheet "Look and language" can be
  opened from the form, and picking a language there sends requests that answer 401 (`src/ui/apps/settings.jsx:9`).

**The sheet "Open faster next time"**

- It shows after each password sign-in on a device where the browser can use a passkey (the test at
  `src/ui/apps/settings.jsx:31`) and "Not my device" was not ticked, until it is answered.
- It is answered when "Add it" worked, when the browser says the device is already added, or when "Not now" is pressed.
  Closing the sheet any other way counts as "Not now". A cancelled Face ID leaves the sheet open. The answer is kept in
  `keep`.
- `addPasskey()` (`src/ui/apps/settings.jsx:40-47`) returns `false` today for cancelled, already added and failed alike. It
  has to say which.

Every screen is checked at 390 px wide, in English and Arabic, light and dark, and in the demo, where the sign-in form is
reached with "Sign out".

### Alerts

An alert goes to the program `~/.ws/notify` and to Telegram when it is connected, and is written to the panel's log with
`event()` (228-238). `notify()` (2400-2411) runs the program first, for up to 30 seconds, and reads `telegram.json` only
after it. That order lets whoever just signed in remove the Telegram file while the program runs. So the alerts below use
two new steps: `alert_plan()` reads the saved language, the program and the Telegram token and chat; `alert_send(plan,
text)` sends to Telegram with the values it was given and starts the program in a thread of its own at the same moment.
`notify(text)` stays as it is for the callers that exist.

**The sign-in alert is on its way before the session exists.** Inside `P.lock` (5534), once the attempt was found right,
the plan is read, the text is fixed and the log line is written. After the lock and before `P.new_session()` (5558), the
Telegram message is sent with a wait of at most 1.5 seconds. Only then is the session made and the answer with the cookie
written. When Telegram did not answer in that time, the send goes on in its thread with the token it already holds.

| When | English | Arabic | Log kind |
|---|---|---|---|
| Every sign-in | Sign-in to your panel: iPhone · Safari, with Face ID or fingerprint, from 203.0.113.9. Not you? Sign it out in Settings now, then over SSH run: ws web reset | دخول على لوحتك: iPhone · Safari، بالبصمة أو Face ID، من 203.0.113.9. مش إنت؟ طلّعه من الإعدادات هلأ، وبعدها من SSH شغّل: ws web reset | none |
| The right password with a wrong code, three times in an hour; at most once an hour | Someone typed your panel password correctly and the code wrong, from 203.0.113.9. Not you? Change the password: in Settings, or over SSH run: ws web passwd | حدا كتب كلمة سر اللوحة صح والكود غلط، من 203.0.113.9. مش إنت؟ غيّر كلمة السر: من الإعدادات، أو من SSH شغّل: ws web passwd | `warn` |
| A way in changed | The way into your panel changed: Face ID or fingerprint added. | تغيّرت طريقة الدخول للوحتك: انضافت بصمة أو Face ID. | none |
| More than 100 wrong sign-ins in an hour; at most once a day | Many wrong sign-ins on your panel in the last hour: 120. | محاولات دخول غلط كثير على لوحتك بآخر ساعة: 120. | `warn` |

The endings of "The way into your panel changed:" / "تغيّرت طريقة الدخول للوحتك:"

| Change | English | Arabic |
|---|---|---|
| `passkey.add` | Face ID or fingerprint added. | انضافت بصمة أو Face ID. |
| `passkey.rm` | Face ID or fingerprint removed. | انشالت بصمة أو Face ID. |
| `totp.on` | the code from an app was turned on. | اشتغل كود من تطبيق. |
| `totp.off` | the code from an app was turned off. | انطفى كود من تطبيق. |
| `password`, `ws web passwd` | the password was changed. | تغيّرت كلمة السر. |
| `telegram.rm`, and `telegram.set` for the chat that is left | Telegram was disconnected. | انفك ربط تيليجرام. |
| `ws web reset` | everything was reset over SSH. Only the new password opens it now. | انمسح كل إشي من SSH. هلأ بتفتح بكلمة السر الجديدة بس. |

- Each alert is one `T(en, ar)`. The sender picks the language the panel was last used in (`saved_ar`, 2395-2397);
  `event()` keeps both. The log line is the first sentence, without "Not you?".
- In an Arabic alert, which is plain text, U+200E stands before and after the device name and the address, as the texts in
  `src/ws.py` already do in other places. Without it an address such as `2001:db8:85a3:8d3` is drawn out of order. A command
  stays last on its line.
- A 12-hour sign-in adds "(not your device, 12 hours)" / "(مش جهازك، 12 ساعة)" after the device name.
- Changes made in the page are raised in `api_do` (5140-5156, 5169-5173, 5185-5188). The plan is read before the change and
  the message is sent from a thread, so the page's answer does not wait. For `telegram.rm` this is what lets the message
  still reach Telegram: the file is removed, the token is already in the plan.
- `telegram.set` tells the chat that is left: inside `tg_setup` (2380-2392), after the new token and chat were accepted and
  before `telegram.json` is written, and only when a Telegram chat was connected before. A first connection or a wrong
  token sends nothing.
- `ws web passwd` and `ws web reset` send their alert directly and wait for it: a thread would end with the command.
  `ws setup` does not alert.
- A failed send is not tried again. The log line is the trace.

Limits, said plainly. When Telegram answers within a second and a half, the sign-in message has left the server before
the person who signed in holds a session. When Telegram is slow or down, or when the program `~/.ws/notify` is the only
channel, that person can still stop the message by stopping the panel. The other alerts can be silenced by someone who
already holds a session, because that session is a shell; the same is true of the log. There is no switch to turn the
sign-in alert off. A sign-in that is refused after the message was sent, because what was checked changed meanwhile, has
already sent and logged it.

### The way back in over SSH

New actions of `ws web` (parser at 5968, handler at 6052-6063, the help text at 5911, and the command lists in `README.md`
and `HANDOFF.md`). Terminal output is English, as for every command.

| Command | What it does |
|---|---|
| `ws web reset` | Asks for a new password twice. Then one call, `set_password(password, reset=True)`: in its one write under the lock it sets the password, removes the code from an app with its spare codes, removes every Face ID and fingerprint key, and signs every device out. Keeps the address, the port and everything else. Prints what it did, and that the panel now opens with the new password alone until Face ID and the code are added again. |
| `ws web signout` | Signs every device out. Changes nothing else. For "I left it open somewhere". |
| `ws web devices` | Prints one line for each signed-in device: name, way in, signed in, last used, address. |
| `ws web passwd` | Does what it does today. Like every password change it now also drops the device records, lifts the limits (below) and sends the alert. |

- **One write, one lock.** `set_password` (4441-4448) takes `locked("panel")` itself, and nothing may wrap it in that lock a
  second time: `locked()` opens the lock file anew and takes `flock` on it at every call (213-225), so a second call in the
  same process waits forever. `set_password` has three callers today (the page at 5188, `ws setup` at 5760, `ws web passwd`
  at 6057); `ws web reset` is the fourth.
- **A file that does not parse is left alone.** `read_json` reads such a file as empty (187-193), and a write would then
  lose the address and the port, which the panel reads from this file when it starts (248). So when `panel.json` exists and
  does not parse, `set_password` stops for every caller and says: "panel.json does not parse. Repair it or move it aside,
  then run this again. With the file moved aside, set the address again with: ws domain".
- **The limits follow the password.** The waits and counts for wrong attempts live in the panel's memory (4715-4716), and
  these commands run in another process. `PanelState` therefore remembers the `salt` it last saw. At every sign-in attempt,
  before `may_try` (5535), it compares the salt in `panel.json` with it; when they differ it empties `fails`, `recent`, the
  count of wrong codes and the lock on the password. `set_password` makes a new salt every time (4444), so a password change
  in the page, `ws web passwd` and `ws web reset` each lift every limit at once, with no restart. `ws web restart` clears
  them too, as today.
- **Why reset removes every key.** A lost phone opens its passkey with the phone's own PIN, and adding Face ID again on the
  devices that are left is one touch each. It gives no new power: whoever has SSH as the panel's user can already write
  that file.
- **An open Browser screen.** Until the Browser screen closes with its session (see [Ending a session](#ending-a-session)),
  `ws web reset` and `ws web signout` also print: "Run `ws web restart` to close an open Browser screen." The change that
  closes it removes that line.

This is the first issue to build, so that no later state exists without a way back.

### The warning

`watch_pass` (2532-2536): the condition becomes "the panel has a public address and the code from an app is off", whatever
keys exist. New text as in the table above. `totp.on` and `totp.off` in `api_do` (5149-5156) clear `P.cache` and start
`watch_pass` in a thread, so that the warning follows within seconds and not at the next minute; `watch_pass` already steps
aside when another run holds its lock (2431). `test/door1.py:30` changes: the warning stays after a passkey is added and
goes after the code is turned on.

`ws doctor` gets no row for this: see [Not doing](#not-doing).

### Wrong codes

A right password followed by a wrong code is the clearest sign that the password is known to someone else. Such attempts
are counted for the panel as a whole, whatever address they come from, in memory in `PanelState`, next to the counters
that exist. Both kinds of code count: six digits, and the spare form `xxxx-xxxx`.

- **Three in an hour:** the alert in the table above, at most once an hour.
- **Five in an hour:** the password is off for an hour. An attempt with a password then answers 429 with the seconds left
  and is not checked. This is looked at before the wait for one address, so the person sees the longer wait first.
- **Two doors stay open, so that the owner is not locked out.** Face ID and fingerprint are not affected. And a spare code
  is still checked while the password is off, under the wait for one address like any attempt: it is 32 random bits and
  cannot be guessed. While the password is off, nothing is added to the count.
- **Repeats.** When five more arrive within a day after the password came back, it is off for twice as long as the last
  time, up to a day. A day without a wrong code forgets the doubling.
- **The cure.** The count and the lock belong to the password they were counted against (D11), so a password change lifts
  them at once. That is also the right step when the password is known to someone else.
- **Who can still be locked out.** An owner with no key for this address and no spare code cannot use the page until the
  lock ends, or until he runs `ws web passwd` over SSH. A wrong clock on the phone or on the server does the same as a
  stranger: only three time steps are accepted (4647-4650).

### Signing in while the panel is being guessed at

- **A passkey attempt is looked at before the lock.** Outside `P.lock`, its challenge must be one that this panel gave and
  that is still good, and its key id must exist. When either is missing, the attempt is refused at once: no pause, no
  count, no lock. An owner whose challenge ran out while the page was open is no longer counted as guessing.
- **Inside the lock** it meets the wait for its own address, but not the rule that lets only known addresses try
  (4736-4738): a signature cannot be guessed, so that rule protects nothing there. A wrong signature counts as a wrong
  attempt for the address.
- **The pause moves out of the lock.** The 0.4 seconds after a wrong attempt (5555) are taken after `P.lock` is released, so
  wrong attempts no longer hold up other sign-ins.
- **Challenges are signed, not stored.** `Challenges` (4557-4573) keeps a list today. A challenge becomes
  `b64u(kind + expiry + 16 random bytes + HMAC-SHA256(key, kind + expiry + random))`, with a key made when the panel
  starts. Checking one means checking the HMAC, the kind and the expiry. A challenge is remembered only once it was used,
  and until its expiry, so that it works once: after a right signature at sign-in, and after `passkey_add`.
  `passkey_start` (4605) uses the same class. Nothing grows with requests. A restart of the panel makes open challenges
  invalid; the page then asks for a new one.
- **An address has to be an address.** A value from `X-Forwarded-For` is used only when `ipaddress.ip_address()` accepts it,
  checked before an IPv6 address is cut to its first four groups (5280). The same holds for private peers when `also` is
  set (5277). Otherwise the attempt is counted, stored and shown under the address of the connection itself; the page and
  the alerts call a loopback address "this server".
- **What stays.** Limits for one address do not bind a program that runs on the server itself: nothing tells its connection
  from the web server's. The limits for the panel as a whole do bind it. The details, and the check that makes this part
  done, are in a private advisory.

## Lost phone: the steps

Before that day: keep the spare codes somewhere that is not the phone, and make sure you can reach the server over SSH
without the panel, from a computer or from the hosting company's console. `ws web reset` cannot be run from the panel's own
terminal when you are signed out.

1. From another device that is still signed in: Settings > Getting in > the phone's row > Sign out. Then remove the phone's
   Face ID key in the same place.
2. With no other device: sign in with the password and a spare code, then do step 1.
3. With nothing but SSH: `ws web reset`, sign in with the new password, add Face ID on the new phone, set up the code from
   an app again and save the new spare codes.
4. If the password or the authenticator app was on the phone, change the password and set up the code from an app again,
   also after steps 1 and 2.
5. A passkey usually lives in your Apple or Google account, not only in the phone. Remove the lost phone from that account
   before you add Face ID again; otherwise the lost phone receives the new key too.
6. If the phone was unlocked when it was taken, treat the server as entered: look at `~/.ssh/authorized_keys`, `crontab -l`
   and the tokens under `~/.ws`. A session is a shell; ending it does not undo what was done with it.
7. A sign-in alert that was not you: step 3, then step 6. Signing the device out is the fast first move, but it is not
   enough: whoever signed in still holds the way in that was used.

Steps 3 to 7 go into the README with the first issue, steps 1 and 2 with the issue that adds the list.

## What this does not protect against

- **A person who holds a live session.** It is a shell as the panel's user: it can edit `panel.json`, remove the Telegram
  token and add an SSH key. The design answers with sessions that end, a sign-in alert that is on its way before the
  session exists, and a fast way to end sessions.
- **A page that imitates the panel** and passes on the password and the code at once. No code of any kind stops that; a
  passkey does. This is why Face ID is the daily way in.
- **A copied cookie**, for as long as it is used, up to 90 days. It makes no row of its own: it shares the row of the
  device it was copied from. What shows it is a last use or an address that is not yours. "Sign out" on that row ends the
  copy and the device together.
- **Another account on the same server**, and a container when the panel also listens for Docker, can reach the panel's
  local port directly. Limits for one address do not bind it, and for a request made on the server the address in the list
  and in an alert is not evidence. It cannot read `panel.json` and cannot forge a passkey.
- **Whoever gets into the Apple or Google account that keeps your passkey** has the passkey. The panel cannot see that: it
  sees a right signature.

## Not doing

| What | Why |
|---|---|
| A code by e-mail or SMS | See the top of this document. |
| A "trusted device" cookie that skips the code | D2. |
| An "Approve" button in Telegram | The panel would have to listen to the bot all the time, and one mistaken tap lets a stranger into a shell. |
| Asking again for the password or Face ID inside the panel, or locking an open panel every day | D8. |
| Tying a session to an address or to a fingerprint of the browser | A phone changes address many times a day. A fingerprint is sent by the browser and can be copied with the cookie. |
| Looking up the country of an address | It would send the owner's addresses to an outside service. |
| Renaming the cookie to `__Host-ws_s` | It would sign every device out at the update, and again after going back to 2.0. |
| Checking the passkey's signature counter | Passkeys that sync through iCloud or Google report 0 every time. |
| Renaming devices | A handful of rows; the name, the way in and the times tell them apart. |
| A new cookie value at every renewal | The page asks from several tabs at once; swapping the value under them signs devices out by accident. |
| Keeping unsaved editor text across a sign-out | With renewal it happens once in 90 days for a device, or when the device is signed out on purpose. Chat drafts already survive. It is a task for the editor, not for sign-in. |
| A `ws doctor` row for the warning | Doctor rows say what the server needs installed and connected, and `ws doctor` would fail on every public panel until the code is on. The warning already shows in Overview and in `ws watch`. |
| Sending the warning to Telegram | It is a state, not an event. It stays in Overview until the code is on. |
| Showing how many spare codes are left, or making new ones | Turning the code off and on again gives six new ones. A count is a later task. |
| An alert when the address changes | The owner runs `ws domain` himself, in a terminal he watches, and it ends by telling him to add Face ID again. |
| A cure for every writer when `panel.json` does not parse | `set_password` refuses to write over such a file. The other writers need a session first, which such a file cannot give; the rest is a task of its own. |
| The private finding about the shared browser | It is not a sign-in change. It has its own advisory and its own task in milestone M4. |

## Decisions for the owner

The owner accepted every recommended answer on 2026-12-27. Each one can still be changed later with a small change.

1. **How long may a device stay signed in?** Recommended: 30 days without use, 90 days at most. With Face ID that costs one
   touch about four times a year for each device.
2. **A Telegram message at every sign-in, or only when something looks wrong?** Recommended: every sign-in. It is a few
   messages in three months, and when Telegram answers within a second and a half the message has left the server before
   the person who signed in can do anything.
3. **`ws web reset` removes Face ID from every device, not only from the lost one, and turns the code off. Is that fine?**
   Recommended: yes. Adding them again is one touch, and on the day you need this command a simple one is safer.
4. **Do you want the code to arrive on Telegram, next to the code from an app?** Recommended: not now. It needs a new
   sign-in step, its own limits and a working Telegram at the moment of sign-in, to do what the app does without a network.
   If you would rather not install an authenticator app, say so and it becomes an issue.
5. **Later: turn the password off completely?** Once both the phone and the computer have Face ID, the password could stop
   opening the panel at all, with `ws web reset` as the only way back. It is the only thing that fully stops guessing and
   fake pages. Recommended: decide after a month of using Face ID on both.
6. **Two Arabic lines have a second wording** (under the table in [The page](#the-page)). Decided: the wording in the
   table stays.

## Test plan

Nobody runs these on a server that is in use. They are additions for the throwaway machine (`test/README.md`): the HTTP
checks next to `test/n1.py` and `test/t3.py`, the page checks next to `test/door1.py`. A copy of the 2.0 file is kept in
`test/rig` for the checks that run old and new code on the same `~/.ws`. The issues below name these lines.

- **Reset.** After `ws web reset`: `keys`, `totp`, `sessions` and `devices` are gone; `url`, `port`, `also`, `seen` and
  `user` are unchanged; the file is still 0600; the old cookie gets 401; the new password signs in without a code; the
  panel was not restarted. With six wrong passwords sent from the test's own address just before, the new password still
  signs in at once. With a `panel.json` that does not parse, `ws web reset` and `ws web passwd` stop with the message and
  the file is as it was.
- **Signout and devices.** `ws web signout`: the old cookie gets 401; the password, the keys and the code are unchanged.
  `ws web devices`: one line for each signed-in device.
- **Browser screen.** With the Browser page open, `ws web signout` from the shell, and a password change from another
  client, each close its WebSocket within 15 seconds. A live session's Browser is not disturbed for two minutes. A hidden
  Browser page opens no new socket.
- **Warning.** Public address, a passkey, no code: the warning shows with the new text. It is gone within 10 seconds after
  the code is turned on, and back within 10 seconds after the code is turned off.
- **Record.** After a password sign-in the cookie has a `Max-Age` of 90 days; in `panel.json` the value under `sessions` is
  a number and `devices` has one record with `name`, `how`, `at`, `used`, `ip` and `app`. `User-Agent` headers of Safari and
  Chrome on an iPhone, Chrome on Android, Edge on Windows, Safari on a Mac and Firefox on Linux give the six expected
  names; a made-up header gives an empty name.
- **Renewal.** With `used` set two hours back, one request moves `used` and the expiry. Twenty more requests do not change
  the file's modification time. Two requests at once write once. While another process holds the lock on `panel.json` for
  five seconds, a request still answers within one second.
- **Hard limit.** With `at` set 89 days back, the expiry becomes exactly `at` + 90 days. With the stored expiry in the
  past: 401.
- **Limit of devices.** 21 sign-ins: 20 sessions and 20 records are left, and the one used longest ago is gone.
- **Old file, new code.** A session with no record works, is not renewed, is listed as "Signed in before the update" and
  can be ended.
- **New file, old code.** After the new code has signed in and renewed, the 2.0 file on the same `~/.ws` answers 200 with
  the same cookie, signs a new device in, writes no traceback, and `devices` is still in the file. After `ws web passwd`
  with the 2.0 file, the new code shows an empty list.
- **Password change.** After a password change by the new code, in the page and with `ws web passwd`, `sessions` and
  `devices` are both empty.
- **The list.** Two clients. The first ends the second: the second's next request is 401, the first is still 200; ending
  it again is 400; an id that is not 12 hex characters is 400. "Sign out all the others" keeps the caller. Each device in
  the answer carries its address.
- **Keys.** A key with another `rp` in `panel.json` is listed with `here: false`, shows its second line in the menu and can
  be removed. `/api/hello` still says `passkey: false` while it is the only key.
- **Alerts.** With an executable `~/.ws/notify` that appends its argument to a file, and a stand-in for Telegram
  (`WS_TG_API`, line 83): one message for each sign-in with the device, the way in and the address, in Arabic when the
  panel's language is Arabic; no part of a made-up `User-Agent` in it; in an Arabic message a sign-in from
  `2001:db8:85a3:8d3::1` shows its address in that order. One message for each change of a way in, with its ending;
  "Disconnect" still reaches the stand-in; connecting another bot tells the chat that is left; `ws web passwd` sends its
  message. With a `~/.ws/notify` that sleeps 20 seconds, removing Telegram right after the sign-in answer does not stop the
  Telegram message. With the Telegram address pointed at a port that never answers, a sign-in still answers in under three
  seconds. After 101 wrong passwords: one message, and no second one that day.
- **Wrong codes.** Five wrong codes after the right password, each from another address: one alert after the third. Then
  the right password with the right six-digit code answers 429 with `off`; the right password with a spare code signs in;
  a passkey signs in. While the password is off, `ws web passwd` from the shell: the new password with a right code signs
  in at once, and the panel was not restarted. After the lock ended and five more wrong codes, `off` is about two hours.
- **While guessed at.** After 101 wrong passwords from changing addresses, a passkey sign-in from a new address works and a
  password sign-in from a new address waits. 10 000 challenge requests from 300 addresses do not stop a sign-in whose
  challenge was given before them. Five passkey answers with an unknown challenge do not make that address wait. A passkey
  sign-in sent while 30 connections keep sending wrong key answers is answered within 3 seconds. The same signed answer
  sent twice is refused the second time. A sign-in sent straight to the port with `X-Forwarded-For: hello world` is listed
  and reported as "this server". The check for requests made on the server itself is in the advisory.
- **Offer.** In a fresh browser profile with a virtual authenticator: a password sign-in shows the sheet; "Add it" adds a
  key; after "Sign out", Face ID opens the panel; the sheet does not show again. In another fresh profile, "Not now" and
  closing the sheet with X each keep it from showing again, and a cancelled Face ID leaves it open. With `/api/hello`
  failing once, the Face ID button appears on the sign-in form within five seconds.
- **Around a sign-out.** With the request blocked, "Sign out" leaves the page signed in and shows the error. After a 401 on
  a signed-in page, the sign-in form shows "This device was signed out" and an open sheet is closed. A first visit, the
  person's own "Sign out" and a password change made on the device do not show the line. On the sign-in form, picking a
  language in "Look and language" leaves that sheet open.
- **12-hour sign-in.** The cookie has no `Max-Age`; the stored expiry is 12 hours ahead; a request with `used` two hours
  back moves `used` and not the expiry; with the stored expiry in the past the answer is 401; the row says "Not your
  device. Out by" and the time; the sheet "Open faster next time" does not show; the alert carries its mark.
- **Screens.** At 390 x 844, English and Arabic, light and dark. The sign-in form with the signed-out line, the code
  field, the 12-hour box and the lock text together, with the keyboard open: every part can be reached by scrolling, and
  the "No connection" line is still centred. The sheet "Open faster next time". Getting in with one device and with five,
  one of them a 12-hour sign-in with the password and a code from an IPv6 address. Nothing is wider than the screen and
  Arabic lines read in order. The same screens in the demo: "Sign out" leads to the sign-in form, the code field shows
  while the demo's code is on, five wrong codes show the lock text, and "Sign out" on a row removes it.
- **By the owner, on his phone, after the update:** add the panel to the home screen, open it from the icon, and report
  whether it asks to sign in once more and whether Face ID opens it with one touch.

## Issues

S1 to S11 are GitHub issues under milestone M5. `MILESTONES.md` has the milestone and `PROGRESS.md` one row for each
issue. Build them in the order of the rows. "Builds" names the parts of this document; "Done when" names lines of the
test plan.

| # | Issue | Priority | After | Builds | Done when |
|---|---|---|---|---|---|
| S1 [#14](https://github.com/ahmaddev27/ws-panel/issues/14) | `ws web reset` and `ws web signout`: the way back in over SSH | P0 | | The way back in over SSH, but for `ws web devices`; the limits follow the password; the hint under the code field, and the form can scroll; README: lost-phone steps 3 to 7 | Reset; Signout and devices (signout) |
| S2 [#15](https://github.com/ahmaddev27/ws-panel/issues/15) | A signed-out device loses the Browser screen too | P0 | | Ending a session: the Browser screen | Browser screen |
| S3 [#16](https://github.com/ahmaddev27/ws-panel/issues/16) | The warning stays for as long as the password alone opens the panel | P0 | | The warning | Warning |
| S4 [#17](https://github.com/ahmaddev27/ws-panel/issues/17) | A device stays signed in while it is used: 30 days without use, 90 days at most | P0 | | Session lifetime; What is stored; Old and new code on the same file; Device name; `new_session` with its proof; the page sends `app` | Record; Renewal; Hard limit; Limit of devices; Old file, new code; New file, old code; Password change |
| S5 [#18](https://github.com/ahmaddev27/ws-panel/issues/18) | Settings lists the signed-in devices and can sign them out | P0 | S4 | Requests and answers: `/api/door`, `device.end`, `device.end_others`; `ws web devices`; The page: the device list; the demo; README: lost-phone steps 1 and 2 | The list; Keys; Signout and devices (devices); Screens (Getting in, the demo) |
| S6 [#19](https://github.com/ahmaddev27/ws-panel/issues/19) | A message and a log line at every sign-in and when a way in changes | P1 | S4, S5 | Alerts, but for the wrong-code row; the Telegram line under the list | Alerts |
| S7 [#20](https://github.com/ahmaddev27/ws-panel/issues/20) | Wrong codes are counted for the panel as a whole | P1 | S1, S6 | Wrong codes; its alert; the lock text of the sign-in form | Wrong codes |
| S8 [#21](https://github.com/ahmaddev27/ws-panel/issues/21) | Offer Face ID right after a password sign-in | P1 | | The sheet "Open faster next time"; the form asks `/api/hello` again | Offer |
| S9 [#22](https://github.com/ahmaddev27/ws-panel/issues/22) | The page around a sign-out | P1 | | Ending a session: the rule for "Sign out"; A page that loses its session | Around a sign-out; Screens (the sign-in form) |
| S10 [#23](https://github.com/ahmaddev27/ws-panel/issues/23) | Face ID keeps working while the panel is being guessed at | P2 | | Signing in while the panel is being guessed at | While guessed at; the check in the advisory |
| S11 [#24](https://github.com/ahmaddev27/ws-panel/issues/24) | "Not my device": a sign-in that ends after 12 hours | P2 | S4, S5 | A sign-in on someone else's device; its box, row and alert mark | 12-hour sign-in |
| 👤 [#25](https://github.com/ahmaddev27/ws-panel/issues/25) | The owner's check on his phone | | S4, S8 | | By the owner, on his phone |

S2 needs nothing from the issues after it, and S1's "every device" is only true once S2 is in; that is why it is second
and P0. The owner's answers to [Decisions for the owner](#decisions-for-the-owner) are collected in [#13](https://github.com/ahmaddev27/ws-panel/issues/13).

The review found four weaknesses whose details are not public until they are fixed. They are kept in private security
advisories of this repository. Three concern sign-in: S7 and S10 fix them. The fourth concerns the shared browser and is
not part of this document; it has its own issue in milestone M4,
[#26](https://github.com/ahmaddev27/ws-panel/issues/26).
