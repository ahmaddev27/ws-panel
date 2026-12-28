# Milestones

The plan for the Workspace panel (`ws`): the milestones, their tasks, and what makes each task done. Where each task stands
is in [PROGRESS.md](PROGRESS.md). The work itself is tracked as [issues](https://github.com/ahmaddev27/ws-panel/issues),
grouped by milestone.

| Mark | Meaning |
|---|---|
| 👤 | Done by the owner, on his own server or phone. It is ticked only when he reports the result |
| 🔒 | The details are in a private security advisory. The issue says what changes |

| Milestone | Goal | Issues |
|---|---|---|
| [M0](#m0--repository-and-baseline) · Repository and baseline | The source is in one repository, it builds on GitHub, and version 2.0 has a release | none |
| [M1](#m1--first-install-on-a-real-server) · First install on a real server | The panel runs next to the live site, with its own address and https, and the owner signs in with Face ID | [#1] [#2] [#3] [#4] |
| [M2](#m2--tried-for-real) · Tried for real | Everything that was tried only on a test server has been tried once for real | [#5] |
| [M3](#m3--developing-from-the-panel) · Developing from the panel | A change goes from an issue to the running panel, from inside the panel | [#6] [#7] |
| [M4](#m4--hardening) · Hardening | Releases that anyone can reproduce, a build on Windows, the tests on GitHub, and what reviews of the code find | [#8] [#9] [#10] [#11] [#26] to [#30] |
| [M5](#m5--sign-in-and-remembered-devices) · Sign-in and remembered devices | A device stays signed in while it is used, the owner sees and ends sessions, and there is a way back over SSH | [#13] to [#25] |

## The order

1. **M1 is first, and it is the owner's.** Nothing else reaches a real server before it. One exception: [#27] and [#28]
   change how the panel writes the owner's own Caddyfile and cron table. They come before the install, [#2] and [#3].
2. **M2 happens along the way:** most of its lines are ticked while M1 is done and the panel is used.
3. **M3 needs M1.** After it, a change is made from inside the panel.
4. **M4 and M5 are work on the code.** They need no server, so they can start now. What they change reaches the owner's
   panel only through the way that M3 proves.
5. **In M5 the first issue is [#14],** the way back in over SSH, so that no later state exists without a way back.

## Rules for every task

They are in [CLAUDE.md](CLAUDE.md). In short: the server is live; nothing in `test/` is run on a server that anyone uses;
every text exists in English and in Arabic; Python 3.8 with the standard library only; the phone comes first; and nothing
about the owner's server is written into this public repository.

## M0 · Repository and baseline

Everything that had to exist before the first task on a server.

| Task | What | Done when |
|---|---|---|
| T0.1 | The source at the root of the repository | Every file lies where the build expects it, and each one is the same as it was handed over |
| T0.2 | A repository on GitHub | `ahmaddev27/ws-panel` exists, and its first commit is the source as handed over |
| T0.3 | No secret in the repository | A search of every file finds no key, password, address or name of a real server |
| T0.4 | The source passes its checks | `src/ws.py` parses as Python 3.8, imports only the standard library, and `pyflakes` prints nothing |
| T0.5 | The handed-over file comes from this source | A fresh build has the same Python part and the same embedded files as the handed-over `ws.py` |
| T0.6 | A complete lock file | `npm ci` works on a clean machine |
| T0.7 | A build check on every push and pull request | GitHub builds `dist/ws.py`, lints it, starts it, and compiles the source with Python 3.8 and 3.13 |
| T0.8 | The documents, in English | README, HANDOFF, SECURITY, CLAUDE, this plan, the progress file and the sign-in spec are in the repository |
| T0.9 | Release v2.0 | The Releases page has `ws.py` and its checksum, and the downloaded file passes `sha256sum -c` |
| T0.10 | Labels, milestones, issues, and a private way to report a weakness | Every task below has an issue under its milestone, and private reporting is on |

## M1 · First install on a real server

👤 All of it is done by the owner, with [HANDOFF.md](HANDOFF.md) as the guide. Each part is one issue with the steps and the
exact commands. The site and its database are not touched; part C adds one file to the web server and reloads it.

| Task | What | Done when | Issue |
|---|---|---|---|
| T1.1 👤 | Backup | A snapshot of the server at the hosting company, and a copy of the database | [#1] |
| T1.2 👤 | System and memory | Ubuntu 20.04 or Debian 11, or newer; Python 3.8 or newer; 1.5 GB or more free in `free -h`, column `available` | [#1] |
| T1.3 👤 | What answers on ports 80 and 443 | Known: nginx, Apache, Caddy or Docker | [#1] |
| T1.4 👤 | The site, before | The site opens, and the start time of its web server is written down | [#1] |
| T1.5 👤 | Names and passwords | A name for the panel, a password for the user `dev`, and a long password for the panel, in a password manager. None of them is typed to Claude | [#1] |
| T1.6 👤 | Download the file and check it | `sha256sum -c ws.py.sha256` prints `ws.py: OK` | [#2] |
| T1.7 👤 | The user `dev`, and the setup | `python3 ws.py setup` ends with `The panel is running.`, with `no` as the answer to `Address:` | [#2] |
| T1.8 👤 | Check | `ws doctor` shows `!!` only on the lines that part D completes; `ws domain` says that the panel answers on this server only; the site and the start time of its web server are unchanged | [#2] |
| T1.9 👤 | A picture of the web server's settings, before | A list of checksums of every file under `/etc/nginx`, `/etc/apache2` and `/etc/caddy` | [#3] |
| T1.10 👤 | The address | `ws domain <name>` ends with `Your panel is ready.`, after one new DNS record | [#3] |
| T1.11 👤 | What changed on the server | The second list differs only by the tool's own files, and the web server was reloaded, not restarted | [#3] |
| T1.12 👤 | On the phone | `https://` with the name opens with a valid certificate and shows the sign-in page | [#3] |
| T1.13 👤 | Getting in | Face ID or fingerprint added, "Code from an app" on, and the spare codes kept somewhere that is not the phone | [#4] |
| T1.14 👤 | Claude accounts | Signed in with the subscription | [#4] |
| T1.15 👤 | GitHub | Connected | [#4] |
| T1.16 👤 | New project | This repository is a project in the panel, and Claude answers in it | [#4] |
| T1.17 👤 | Tools | Node.js and Chrome are installed from the Store | [#4] |
| T1.18 👤 | Alerts on Telegram | Connected, and the message of "Try it" arrived | [#4] |
| T1.19 👤 | Servers | Only when the site runs on another server: that server is added, with what runs on it | [#4] |

## M2 · Tried for real

👤 Version 2.0 was tested on a test server, with stand-ins for everything outside it. These lines are what nobody has tried
for real yet (HANDOFF.md, section 10). One issue holds the list: [#5]. A line that does not work gets an issue of its own.

| Task | What | Done when |
|---|---|---|
| T2.1 👤 | A real Claude subscription | Signing in works, Claude answers in a project, and the session shows in the Claude app on the phone |
| T2.2 👤 | The install of Claude Code by the setup | `ws doctor` shows `ok` on the line `Claude Code` |
| T2.3 👤 | A real Let's Encrypt certificate | The address opens with a valid certificate, and about 60 days later its expiry date has moved by itself |
| T2.4 👤 | A real GitHub: pull and push | A pull, a commit and a push from a project, and the commit shows on GitHub |
| T2.5 👤 | A real GitHub runner | Only if wanted, and only with a private repository. See the note below |
| T2.6 👤 | A real Telegram | "Try it" sends a message, and a real alert arrives when Claude waits for an answer |
| T2.7 👤 | A real iPhone | Face ID, the panel from the home screen, typing in the Terminal, and the shared Browser |
| T2.8 👤 | The real `systemctl reload` | Ticked with T1.11: the web server took the new file with a reload |
| T2.9 👤 | A site over IPv6 | Only when the site opens over IPv6: it still does after T1.10 |
| T2.10 👤 | A full reboot | **The server is not rebooted for this test.** After the next reboot that happens anyway, the panel, the projects and the site are back within five minutes |

> [!WARNING]
> **Never attach a self-hosted runner to this repository.** It is public: a pull request from a stranger could then run its
> own code on the runner, and the runner is the owner's server. `ws runner add` is for private repositories only.

## M3 · Developing from the panel

| Task | What | Done when | Issue |
|---|---|---|---|
| T3.1 👤 | Build on the server | In the Shell of the project, `npm ci && npm run build` ends with a line like `dist/ws.py 1136 KB` | [#6] |
| T3.2 👤 | The panel on the side | `./dev.sh` opens a second panel at `localhost:8790` in the panel's Browser, and `./dev.sh stop` closes it while the panel in use keeps running | [#6] |
| T3.3 | The first change, from an issue to the running panel | One issue is closed by a merged pull request, and the panel in use has the change. Suggested: [#22] | [#7] |
| T3.4 | The task list shows GitHub issues and milestones | The list under "Done when" in `docs/specs/tasks-github.md` holds. Waits for the owner's yes to the design | [#35] |

## M4 · Hardening

| Task | What | Done when | Issue |
|---|---|---|---|
| T4.1 | Releases are built by the build check | Pushing a tag creates the release with `ws.py` and its checksum; building the same tag twice gives the same checksum; a script compares two files by content | [#8] |
| T4.2 | `npm run build` works on Windows | It ends with `dist/ws.py … KB` on Windows 11, the file has no CR byte, and the build check also builds on Windows | [#9] |
| T4.3 | The page starts in the phone's language | A browser set to Arabic, with nothing saved, opens the sign-in page in Arabic | [#10] |
| T4.4 | The tests run in the build check | A pull request shows the result of `test/all.sh` and `test/door1.py`, on a machine that GitHub hosts and throws away | [#11] |
| T4.5 🔒 | The panel checks who answers on the shared browser's port | The check that the advisory names passes, and `test/browser1.py` and `test/mcp1.py` still pass | [#26] |
| T4.6 | `ws domain` never passes the owner's Caddyfile through a text that can hold other output | With a `sudo` that prints a warning on every call, the Caddyfile and its copy stay byte for byte what they were, and a refused file is given back unchanged | [#27] |
| T4.7 | Autostart never writes a cron table that it could not read first | The owner's own cron jobs survive autostart on and off, and a `crontab` that fails changes nothing | [#28] |
| T4.8 | "Download as zip" checks the size and the free room | A folder above the limit is refused with a message, and nothing is left in the temp folder | [#29] |
| T4.9 | Saving in the editor keeps the file's owner and group | A file with another group has the same owner, group and mode after a save | [#30] |

What a review of the code finds is added here as a task. A weakness gets a private advisory first ([SECURITY.md](SECURITY.md)).

## M5 · Sign-in and remembered devices

The design, the reasons and the test plan are in [docs/specs/sign-in.md](docs/specs/sign-in.md). In short: no code by
e-mail. Face ID or the fingerprint is the daily way in, and the password with the code from an app is the spare one. A
device stays signed in while it is used: 30 days without use, 90 days at most.

Build the issues in this order. "Done when" names lines of the test plan in the spec.

| Task | What | Done when | After | Issue |
|---|---|---|---|---|
| 👤 | The owner's answers to six questions | Every question has an answer. Work can start with the recommended ones | | [#13] |
| S1 | `ws web reset` and `ws web signout`: the way back in over SSH | Reset; Signout and devices (signout) | | [#14] |
| S2 | A signed-out device loses the Browser screen too | Browser screen | | [#15] |
| S3 | The warning stays for as long as the password alone opens the panel | Warning | | [#16] |
| S4 | A device stays signed in while it is used: 30 days without use, 90 days at most | Record; Renewal; Hard limit; Limit of devices; Old file, new code; New file, old code; Password change | | [#17] |
| S5 | Settings lists the signed-in devices and can sign them out | The list; Keys; Signout and devices (devices); Screens | S4 | [#18] |
| S6 | A message and a log line at every sign-in and when a way in changes | Alerts | S4, S5 | [#19] |
| S7 🔒 | Wrong codes are counted for the panel as a whole | Wrong codes | S1, S6 | [#20] |
| S8 | Offer Face ID right after a password sign-in | Offer | | [#21] |
| S9 | The page around a sign-out | Around a sign-out; Screens | | [#22] |
| S10 🔒 | Face ID keeps working while the panel is being guessed at | While guessed at; the check in the advisory | | [#23] |
| S11 | "Not my device": a sign-in that ends after 12 hours | 12-hour sign-in | S4, S5 | [#24] |
| 👤 | The owner's check on his phone, after the update | He reports what the home-screen icon, Face ID and the Arabic texts do on his phone | S4, S8 | [#25] |

S1 to S3 and S9 change little and stand alone. S4 is the large one: it changes what is stored and how long a session lasts,
and it has to work with a file written by version 2.0, and the other way round.

## Later

Not planned now. Each one becomes an issue when the owner asks for it.

| What | Why not now |
|---|---|
| A sign-in code on Telegram, next to the code from an app | It needs a new sign-in step and a working Telegram at the moment of sign-in. Question 4 in [#13] |
| Turning the password off completely | Only after a month of Face ID on both the phone and the computer. Question 5 in [#13] |
| Showing how many spare codes are left, and making new ones | Turning the code off and on again gives six new ones |
| The panel behind a way in that only the web server can open, in place of a port on the server | It changes the install and `ws domain`. Named in the spec, under "What this does not protect against" |
| More than one user, with roles | The panel is for one person. Being signed in is a shell on the server |
| Changing the settings of a hosting panel such as aaPanel or Plesk | The tool prints the values, and the owner adds them there |
| A licence for the code | The owner decided against one for now: all rights reserved ([#12]). It can be opened later |

## Going back

Nothing here needs a milestone to be undone. On the server, as the user `dev`:

| What | How |
|---|---|
| Take the panel off the internet | `ws domain off` |
| Stop all of it at once | `ws autostart off`, then `ws domain off`, then `tmux kill-server`. The site is not affected. To bring it back: `ws autostart on`, `ws up`, `ws domain <name>` |
| Remove all of it | `ws uninstall`, from a plain ssh login and not from inside tmux. `~/projects` and the main Claude account stay |
| The last way back | The snapshot of T1.1 |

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
