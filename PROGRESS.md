# Progress

Where each task of [MILESTONES.md](MILESTONES.md) stands, and how the finished ones were checked. A row is set in the same
commit that finishes its task.

Last update: 2026-12-28.

| Milestone | Tasks | Done | State |
|---|---|---|---|
| M0 · Repository and baseline | 10 | 10 | Done |
| M1 · First install on a real server | 19 | 8 | The panel is installed. [#4] is next. [#3], the address, waits for M5 |
| M2 · Tried for real | 10 | 0 | Starts with M1 |
| M3 · Developing from the panel | 4 | 1 | Needs M1 |
| M4 · Hardening | 9 | 8 | [#8] is left: the first release made by the build check |
| M5 · Sign-in and remembered devices | 13 | 10 | S1 to S6 and S8 to S10 are built. [#20] is next |

## What comes next

| Who | What |
|---|---|
| 👤 The owner | [#4]: the first fifteen minutes. [#3], the address, after M5 |
| Claude | M5 from [#14] on, and the rest of M4. Each change is a pull request that closes its issue |

Marks: ✅ done, 🔄 being worked on, ⬜ open, 👤 done by the owner, 🔒 details in a private advisory.

## M0 · Repository and baseline

| Task | State | How it was checked |
|---|---|---|
| T0.1 The source at the root | ✅ 2026-12-26 | Checksums of the 80 files before and after the move: all the same |
| T0.2 A repository on GitHub | ✅ 2026-12-26 | The first commit, `a68ee91`, is the source as handed over. `main` on GitHub is the local `main` |
| T0.3 No secret in the repository | ✅ 2026-12-26 | A search of every file for keys, tokens, passwords, e-mail addresses, IPs and domains found two made-up keys that the tests use (`test/rig/claude:18`, `test/t2b.py:30`) and example addresses. Nothing real |
| T0.4 The source passes its checks | ✅ 2026-12-26 | `src/ws.py` (6088 lines) parses with the grammar of Python 3.8, every import is in the standard library, and `pyflakes` prints nothing. The build check repeats this on every push |
| T0.5 The handed-over file comes from this source | ✅ 2026-12-26 | A fresh build with Node 24 has the same Python part, and each of the 11 embedded files is the same after decompression. The bytes of the whole file differ because of the gzip header: [#8] |
| T0.6 A complete lock file | ✅ 2026-12-26 | With the handed-over lock file, `npm ci` stopped in the build check: 25 packages of esbuild were missing. Since commit `fcf8b0c` it passes |
| T0.7 A build check | ✅ 2026-12-26 | [Run 51950346543](https://github.com/ahmaddev27/ws-panel/actions/runs/51950346543) on `fcf8b0c`: Build, Python 3.8 and Python 3.13 are green |
| T0.8 The documents, in English | ✅ 2026-12-26 | A second reader compared the English HANDOFF with the Arabic original: a faithful translation. Four readers reviewed the sign-in spec, and each of their 71 findings was checked against the code before the spec was revised |
| T0.9 Release v2.0 | ✅ 2026-12-26 | Tag `v2.0` on `a68ee91`. Both files were downloaded again from the release, and `sha256sum -c` printed `ws.py: OK` (1,167,366 bytes) |
| T0.10 Labels, milestones, issues, private reporting | ✅ 2026-12-26 | 7 labels of the project, 5 milestones, issues [#1] to [#26], private reporting of weaknesses on, and four draft advisories |

## M1 · First install on a real server

| Task | State | How it was checked |
|---|---|---|
| T1.1 👤 Backup | ✅ [#1] | The owner, 2026-12-28: a snapshot of the same day shows in the hosting panel, and a copy of the database was made and checked for its last line |
| T1.2 👤 System and memory | ✅ [#1] | The owner sent the output: Ubuntu 24.04, Python 3.12, more than 1.5 GB available |
| T1.3 👤 What answers on ports 80 and 443 | ✅ [#1] | The owner sent the output of the `ss` command |
| T1.4 👤 The site, before | ✅ [#1] | The owner. The site's containers were listed with their start times before the setup |
| T1.5 👤 Names and passwords | ✅ [#1] | The owner, 2026-12-28: he chose the two passwords and the name himself |
| T1.6 👤 Download the file and check it | ✅ [#2] | The owner: release v2.0.1, and `sha256sum -c` printed `ws.py: OK` |
| T1.7 👤 The user `dev`, and the setup | ✅ [#2] | The owner sent the end of the screen: `The panel is running.`, with `no` as the address. The first run of 2.0.1 on a real server |
| T1.8 👤 Check | ✅ [#2] | The owner sent the output: `ws doctor` shows only the two expected `!!` lines, `ws domain` says this server only, the cron table has the two lines, and apt's history shows that the setup installed `gh` and changed no other package. The site's database was not restarted |
| T1.9 👤 The web server's settings, before | ⬜ [#3] | |
| T1.10 👤 The address | ⬜ [#3] | |
| T1.11 👤 What changed on the server | ⬜ [#3] | |
| T1.12 👤 On the phone | ⬜ [#3] | |
| T1.13 👤 Getting in | ⬜ [#4] | |
| T1.14 👤 Claude accounts | ⬜ [#4] | |
| T1.15 👤 GitHub | ⬜ [#4] | |
| T1.16 👤 New project | ⬜ [#4] | |
| T1.17 👤 Tools | ⬜ [#4] | |
| T1.18 👤 Alerts on Telegram | ⬜ [#4] | |
| T1.19 👤 Servers | ⬜ [#4] | |

## M2 · Tried for real

| Task | State | How it was checked |
|---|---|---|
| T2.1 👤 A real Claude subscription | ⬜ [#5] | |
| T2.2 👤 The install of Claude Code by the setup | ⬜ [#5] | |
| T2.3 👤 A real Let's Encrypt certificate | ⬜ [#5] | |
| T2.4 👤 A real GitHub: pull and push | ⬜ [#5] | |
| T2.5 👤 A real GitHub runner, on a private repository only | ⬜ [#5] | |
| T2.6 👤 A real Telegram | ⬜ [#5] | |
| T2.7 👤 A real iPhone | ⬜ [#5] | |
| T2.8 👤 The real `systemctl reload` | ⬜ [#5] | |
| T2.9 👤 A site over IPv6 | ⬜ [#5] | |
| T2.10 👤 A full reboot, without rebooting for the test | ⬜ [#5] | |

## M3 · Developing from the panel

| Task | State | How it was checked |
|---|---|---|
| T3.1 👤 Build on the server | ⬜ [#6] | |
| T3.2 👤 The panel on the side | ⬜ [#6] | |
| T3.3 The first change, from an issue to the running panel | ⬜ [#7] | |
| T3.4 The task list shows GitHub issues and milestones | ✅ [#35] | `checks/issues.py` with a stand-in `gh`, in the build check on Python 3.8 and 3.13: the list and its order, pull requests left out, each action, bad numbers, a refused request, a missing `gh`. An independent review of the change. Not looked at on a phone and not tried with a real repository |

## M4 · Hardening

| Task | State | How it was checked |
|---|---|---|
| T4.1 Releases are built by the build check | 🔄 [#8] | The release job is written and reviewed. The new release job has **not made a release yet**: it is skipped on a pull request, so pushing a tag, and building one tag twice, are not tried. `compare.py` said "same content" for `ws.py` of v2.0.1 and a file packed again by the new `pack.py` from its unpacked page files (not a full `npm` build), after Windows line ends were taken out |
| T4.2 `npm run build` works on Windows | ✅ 2026-12-28 | [#9]. The build check has a job that builds on a Windows machine and looks for line ends that do not belong. It passes |
| T4.3 The page starts in the phone's language | ✅ 2026-12-28 | [#10]. `checks/lang.mjs` in the build check: 17 cases of saved choice and browser languages. A browser that opened an earlier version starts by its own language too. Not looked at on a phone |
| T4.4 The tests run in the build check | ✅ 2026-12-28 | [#11]. Run 52344623858 on a pull request, in an `ubuntu:24.04` container on a GitHub machine: `all.sh`, `live1`, `door1`, `web1`, `screens1`, `browser1`, `mcp1` and `first` pass, none skipped. `first` uses Ubuntu's Python and tmux, not the old versions. A failing test made the check red in earlier runs |
| T4.5 🔒 The panel checks who answers on the shared browser's port | ✅ 2026-12-28 [#26] | `checks/browser_port.py` in the build check, as a user who is not root and as root with a real second user. `test/browser1.py` and `test/mcp1.py` pass in the tests job of the build check, with Chrome on that machine. Not tried on the owner's server |
| T4.6 The owner's Caddyfile is copied, never passed through a text | ✅ [#27] | `checks/caddyfile.py`: a Caddyfile in a temp folder, a `sudo` that warns on every call, a `caddy` that refuses, a write that fails halfway and a reload that fails, on GitHub's machines with Python 3.8 and 3.13, as root and as a normal user. Not tried with a real Caddy |
| T4.7 Autostart never writes a cron table that it could not read | ✅ [#28] | `checks/autostart.py`: a stand-in `crontab` that warns, fails, hangs or refuses to write, on GitHub's machines with Python 3.8 and 3.13. Not tried with a real cron |
| T4.8 "Download as zip" checks the size and the free room | ✅ 2026-12-28 [#29] | `checks/files.py` in the build check, as non-root and as root in the Python 3.8 and 3.13 containers; the refusals, the small temp folder, the growing file and the full disk are tried on stand-in folders. Not tried in the page on a phone |
| T4.9 Saving in the editor keeps the file's owner and group | ✅ 2026-12-28 [#30] | `checks/files.py` in the build check, as non-root and as root in the Python 3.8 and 3.13 containers; owner, group and mode after a save, the write in place and its refusals, with patched calls where the user cannot arrange them. Not tried in the page on a phone |

## M5 · Sign-in and remembered devices

Spec: [docs/specs/sign-in.md](docs/specs/sign-in.md).

| Task | State | How it was checked |
|---|---|---|
| 👤 The owner's answers to six questions | ✅ [#13] | The owner accepted all six recommended answers in the conversation on 2026-12-27. Nothing in the spec or in the issues had to change |
| S1 `ws web reset` and `ws web signout` | ✅ [#14] | `checks/signin.py` in the build check on Python 3.8 and 3.13: a panel on a free local port in a temporary folder, with the command run in another process. Reset and signout change what they should and nothing else, an old cookie is refused at once, a sign-in or a request that was under way does not outlive them, a broken or foreign file is refused. An independent review, whose findings were fixed in the same pull request. Not tried on a phone or on a real server |
| S2 A signed-out device loses the Browser screen too | ✅ [#15] | `checks/signin.py` in the build check on Python 3.8 and 3.13: a panel on a free local port in a temporary folder, with the command run in another process. A real WebSocket closes on signout, Sign out, a password change and expiry, and a live one stays. An independent review, whose findings were fixed in the same pull request. Not tried on a phone or on a real server |
| S3 The warning stays while the password alone opens the panel | ✅ [#16] | `checks/signin.py` in the build check on Python 3.8 and 3.13: a panel on a free local port in a temporary folder, with the command run in another process. The warning is on and off in each case of the spec. An independent review, whose findings were fixed in the same pull request. Not tried on a phone or on a real server |
| S4 A device stays signed in while it is used | ✅ 2026-12-28 | `checks/signin.py`: the record and the device names, renewal at most once an hour and without waiting for the lock, the 90-day limit, 20 devices, sessions from before the change, and records dropped with their sessions. Run on Windows with stand-ins for the POSIX modules, where only the file-mode case fails; the build check runs it on Python 3.8 and 3.13. The 2.0.1 file was run by hand on the same settings. The page was not built here, and nothing was tried on a phone |
| S5 Settings lists the signed-in devices | ✅ 2026-12-28 | [#18]. `checks/signin.py`: the list, signing out one device or all the others, keys of another address and `ws web devices`. `checks/page.mjs`: the texts of a row and of a key. The demo's list was opened in headless Chrome at 390 px, in English and Arabic, light and dark, with five rows: nothing is cut and "Sign out" removes a row. The one-device case and the key menu were not opened. Run on Windows with stand-ins for the POSIX modules, where the file-mode case and the two lock cases fail. Not looked at on a phone |
| S6 A message at every sign-in and when a way in changes | ✅ 2026-12-28 [#19] | `checks/signin.py`, with a program that writes what it gets and a stand-in for Telegram: each sign-in, each change of a way in, a program that hangs, a Telegram that never answers, more than 100 wrong attempts. The page builds; the line under the device list was not looked at in a browser |
| S7 🔒 Wrong codes are counted for the panel as a whole | ⬜ [#20] | |
| S8 Offer Face ID right after a password sign-in | ✅ 2026-12-28 | [#21]. `checks/page.mjs` in the build check: when the question shows and what answers it. The line **Offer** of the test plan in headless Chrome at 390 px with a virtual authenticator, against the panel's request handler with made-up state. Not looked at on a phone |
| S9 The page around a sign-out | ✅ 2026-12-28 | [#22]. `checks/page.mjs` in the build check: a lost session, an own sign-out and a request with no answer. The line **Around a sign-out** of the test plan in headless Chrome at 390 px, the form with the line in both languages, light and dark. Not looked at on a phone |
| S10 🔒 Face ID keeps working while the panel is being guessed at | ✅ 2026-12-28 [#23] | `checks/signin.py` with a real key and real signatures: after 101 wrong passwords a passkey signs in from a new address and a password waits; 10 000 challenge requests from 300 addresses leave an earlier one good; unknown challenges and keys are not counted; with 30 connections sending wrong key answers a sign-in is answered within 3 seconds; a signed answer works once; only an address counts as one. Run on Windows with stand-ins for `fcntl` and `pwd`, where the file-mode case fails. Not tried on a phone or a server. The list and `ws web devices` call a loopback address "this server"; the alerts are [#19] |
| S11 "Not my device": a sign-in that ends after 12 hours | ⬜ [#24] | |
| 👤 The owner's check on his phone | ⬜ [#25] | |

## Decisions

| Date | Decision | Who, and why |
|---|---|---|
| 2026-12-26 | The project in this repository is the Workspace panel itself, under the name `ws-panel` | The owner |
| 2026-12-26 | The repository is public | The owner, so that the build check can run. The rules that follow from it are in [CLAUDE.md](CLAUDE.md) |
| 2026-12-26 | Everything on GitHub is in English | The owner. The Arabic handoff is in the history of `HANDOFF.md`, commit `a68ee91` |
| 2026-12-26 | Tasks are GitHub issues under milestones. MILESTONES.md is the plan and this file is the record | The owner asked for issues. It replaces the first choice, a task list in files only |
| 2026-12-26 | Release v2.0 is the handed-over file itself, not a new build | Claude. It is the file that its author tested, and a new build differs in its bytes (#8) |
| 2026-12-28 | No licence: all rights reserved. The README says so in its own section | The owner ([#12]) |
| 2026-12-28 | The address ([#3]) comes after the sign-in work of M5 | The owner, on Claude's advice |
| 2026-12-28 | The first four commits keep their author address | The owner. Rewriting them would change every commit and both releases |
| 2026-12-27 | Release 2.0.1 is built by GitHub from `main` and holds [#27] and [#28]. The install uses it instead of 2.0 | The owner. Nobody has run this build on a real machine: its two changes were checked with stand-ins only |
| 2026-12-26 | Sign-in: no code by e-mail. Face ID is the daily way in, the password with a code from an app is the spare one, and a device is remembered by its session | Proposed by Claude in the spec. The owner accepted it, with the six recommended answers of [#13], on 2026-12-27 |
| 2026-12-26 | A weakness is written down in a private security advisory, and its issue says only what changes | Claude, because the repository is public |
| 2026-12-26 | No self-hosted runner on this repository, and tests only on machines that GitHub hosts | Claude, because a pull request from a stranger would run on the owner's server |

## Log

- 2026-12-26: The source was moved to the root of the repository and committed as handed over (`a68ee91`). The repository was
  created on GitHub.
- 2026-12-26: A build check was added (`c060a88`, `8a6879e`). The lock file was completed, and the check is green (`fcf8b0c`).
- 2026-12-26: Release v2.0 was published. Labels, milestones and issues [#1] to [#12] were created.
- 2026-12-26: The sign-in spec was written, reviewed by four readers and revised. Issues [#13] to [#26] and four private
  advisories were created.
- 2026-12-26: README, HANDOFF and SECURITY in English, this file and MILESTONES.md were added. M0 is done.
- 2026-12-27: A full read of the code, with every reported problem read again by a second reader, gave issues [#27] to
  [#30]. [#27] and [#28] come before the install.
- 2026-12-27: The owner accepted the six recommended answers about sign-in. [#13] is closed.
- 2026-12-27: Autostart reads the cron table before it writes it, and keeps a copy ([#28]). `checks/` holds checks that
  are safe to run anywhere; the build check runs them.
- 2026-12-27: `ws domain` copies the owner's Caddyfile with `cp -p` and never passes it through a text, and
  `ws domain off` has Caddy check the file before the reload ([#27]).
- 2026-12-27: Version 2.0.1, so that the install gets both fixes. The install can go on once its release is out.
- 2026-12-27: Release v2.0.1 was published from the file that the build check made on `main` (`932d57c`). It was
  downloaded again and `sha256sum -c` printed `ws.py: OK`. [#2] downloads it. Nobody has run this build on a real machine.
- 2026-12-28: The owner decided the licence: none, all rights reserved. [#12] is closed.
- 2026-12-28: The owner did [#1] and [#2] on his server with release v2.0.1: the first run of that build on a real
  machine. The panel runs and answers on the server only. What was there before was not restarted by it.
- 2026-12-28: The owner chose a name for the panel: [#1] is closed. [#3] moves behind M5.
- 2026-12-28: The owner asked for the task list to be tied to GitHub issues and milestones. Designed in
  `docs/specs/tasks-github.md`, [#35], T3.4.
- 2026-12-28: The owner said yes to the design and it is built: the Tasks screen of a project shows its GitHub
  issues under their milestones, and a note can be made into an issue. Checked with a stand-in `gh` only.
- 2026-12-28: [#9] and [#10]: the build runs on Windows, and the page starts in the language of the phone.
- 2026-12-28: The first three sign-in tasks are built ([#14], [#15], [#16]): `ws web reset` and `ws web signout`,
  the Browser screen follows a sign-out, and the warning stays while the password alone opens the panel.
- 2026-12-28: [#29] and [#30] are done: a zip download is checked for size and room before it is written, and
  the editor's save keeps a file's owner, group and mode.
- 2026-12-28: [#26] is done: the panel talks to the shared browser's port only while its own user answers there, and Claude's
  browser tool reaches it through a port that the panel's program holds.
- 2026-12-28: [#21]: after a password sign-in the panel offers Face ID on that device, and the sign-in form keeps
  asking whether Face ID exists.
- 2026-12-28: [#22]: "Sign out" shows the sign-in form only once the panel has answered, and a device that was signed
  out from elsewhere is told so on that form.
- 2026-12-28: [#17]: a device stays signed in while it is used, for 30 days without use and 90 days in all. The panel
  keeps a record of each signed-in device, and at most 20 of them.
- 2026-12-28: [#18]: Settings lists the signed-in devices and can sign one out, or all the others. `ws web devices`
  prints the same list.
- 2026-12-28: [#23]: a passkey meets only the wait of its own address, challenges are signed with a key made at start,
  and only an address is counted as one.
- 2026-12-28: [#8] and [#11]: a pushed tag publishes the release from the build check (not tried yet), and the tests in
  `test/` run there on every pull request.
- 2026-12-28: [#19]: every sign-in and every change of a way in sends a message to the program `~/.ws/notify` and to
  Telegram and is written to the log, and more than 100 wrong sign-ins in an hour send one, once a day.

[#1]: https://github.com/ahmaddev27/ws-panel/issues/1
[#2]: https://github.com/ahmaddev27/ws-panel/issues/2
[#3]: https://github.com/ahmaddev27/ws-panel/issues/3
[#4]: https://github.com/ahmaddev27/ws-panel/issues/4
[#5]: https://github.com/ahmaddev27/ws-panel/issues/5
[#6]: https://github.com/ahmaddev27/ws-panel/issues/6
[#7]: https://github.com/ahmaddev27/ws-panel/issues/7
[#35]: https://github.com/ahmaddev27/ws-panel/issues/35
[#8]: https://github.com/ahmaddev27/ws-panel/issues/8
[#9]: https://github.com/ahmaddev27/ws-panel/issues/9
[#10]: https://github.com/ahmaddev27/ws-panel/issues/10
[#11]: https://github.com/ahmaddev27/ws-panel/issues/11
[#12]: https://github.com/ahmaddev27/ws-panel/issues/12
[#13]: https://github.com/ahmaddev27/ws-panel/issues/13
[#14]: https://github.com/ahmaddev27/ws-panel/issues/14
[#15]: https://github.com/ahmaddev27/ws-panel/issues/15
[#16]: https://github.com/ahmaddev27/ws-panel/issues/16
[#17]: https://github.com/ahmaddev27/ws-panel/issues/17
[#18]: https://github.com/ahmaddev27/ws-panel/issues/18
[#19]: https://github.com/ahmaddev27/ws-panel/issues/19
[#20]: https://github.com/ahmaddev27/ws-panel/issues/20
[#21]: https://github.com/ahmaddev27/ws-panel/issues/21
[#22]: https://github.com/ahmaddev27/ws-panel/issues/22
[#23]: https://github.com/ahmaddev27/ws-panel/issues/23
[#24]: https://github.com/ahmaddev27/ws-panel/issues/24
[#25]: https://github.com/ahmaddev27/ws-panel/issues/25
[#26]: https://github.com/ahmaddev27/ws-panel/issues/26
[#27]: https://github.com/ahmaddev27/ws-panel/issues/27
[#28]: https://github.com/ahmaddev27/ws-panel/issues/28
[#29]: https://github.com/ahmaddev27/ws-panel/issues/29
[#30]: https://github.com/ahmaddev27/ws-panel/issues/30
