# Workspace panel (`ws`)

A personal web panel that turns one VPS into a workspace: every project gets a folder in `~/projects`, a tmux session and its own
Claude Code. The whole product is one file, `dist/ws.py` (Python 3.8+, standard library only, with the web page folded in).
The owner uses it mainly from a phone, in Palestinian Arabic or English, on a server that also runs his live site and its database.

## Rules

- **The server is live.** Never stop, restart or reconfigure nginx, Apache, Caddy, Docker or a database, and never connect to one.
- **Never run anything in `test/` here.** Those tests rebuild users, web server settings and a database. They refuse to start unless
  `WS_THROWAWAY=yes`; do not set it on a server that anyone uses.
- Try a change with `./dev.sh` (own settings, projects, tmux and port), not by restarting the panel that is in use.
- Every text that a person reads exists in both languages: `T(en, ar)` and `Err(en, ar)` in Python, `L(en, ar)` in the page. The Arabic
  is spoken Palestinian, short and plain. In Arabic lines keep Latin words apart from the Arabic around them, so that they read in order.
- No new Python packages, and nothing newer than Python 3.8 and tmux 2.9.
- What runs on the phone comes first: check 390 px wide, in both languages, light and dark.

## Plan and progress

`MILESTONES.md` is the plan: the milestones, their tasks, and what makes each task done. `PROGRESS.md` says where each task stands.
Every task has a GitHub issue under its milestone, and a change closes its issue with `Closes #N` in the pull request. When a task
is finished, in the same commit: set its row in `PROGRESS.md`, write in that row how it was checked, update the table at the top,
and add a dated line to the log at the end. A task marked 👤 is done by the owner on his server: tick it only when he reports the
result. Designs are in `docs/specs/`; sign-in is `docs/specs/sign-in.md`.

## The repository is public

- Everything on GitHub is in English: files, issues, milestones, releases and commit messages. The texts of the panel itself stay in
  both languages.
- Nothing about the owner's server goes into a file, an issue, a comment or a commit: no address, IP, domain, user name or secret.
- A weakness in the code goes into a private security advisory, with the way to use it (`SECURITY.md`). Its issue says what changes.
- Never attach a self-hosted runner to this repository: a pull request from a stranger could then run its own code on the owner's
  server. `ws runner add` is for private repositories. Tests run only on machines that GitHub hosts.

## Build and check

    npm ci                    # once
    npm run build             # dist/ws.py
    python3 -m pyflakes src/ws.py
    ./dev.sh                  # then open localhost:8790 in the panel's Browser
    python3 dist/ws.py setup  # install it: projects and settings stay

## `src/ws.py`, from top to bottom

| Part | What is there |
|---|---|
| live work on this server | `live_services`, `live_folder`, `need_room`, `step_back`, `LIVE_ASK`, `APT_SAFE`: what keeps the live site safe |
| reading Claude's screen | `read_screen` turns a tmux pane into a state: idle, busy, ask, retry. Questions are answered by moving to the choice |
| accounts, skills, plugins | one `CLAUDE_CONFIG_DIR` per account in `~/.ws/accounts`, with skills and conversations shared by links |
| git and GitHub | `git_info`, `git_do`, `ci_*`, through `git` and `gh` |
| projects | `proj_new`, `proj_up`, `write_brief` (the rules that Claude reads), `task_op` |
| servers | ssh aliases in `~/.ssh/ws_hosts`, `server_probe` |
| runners | GitHub's self-hosted runner in the project's own tmux window |
| running things | `run_plan`, `SUPERVISOR`, `cmd_exec`: what each tmux window runs, and how it comes back |
| watching | `watch_pass` every minute from the panel and every 5 from cron; alerts, statistics, Telegram |
| the shared browser | Chrome over a pipe; `Relay` lets only this user in; `Viewer` draws it for the page |
| files, memory, tools | `fs_*`, `api_memory`, `TOOLS` |
| your own address | `web_add` and friends: one file for nginx or Apache, never the default site; `domain_off` |
| the web panel | `Handler`, `api_get`, `api_do`, sign-in, passkeys, codes |
| the command line | `cmd_setup`, `cmd_uninstall`, `main` |

## `src/ui`

`lib.js` (store, requests, `L`), `parts.jsx` (buttons, dialogs, the list of screens in `APPS`), `shell.jsx` (sidebar and panes on a
computer, bottom bar on a phone), `term.jsx`, `chart.jsx`, `md.jsx`, `cm.js` (the editor, loaded when needed), `os.css`, and one file per
screen in `apps/`. To add a screen: a file in `apps/`, a line in `apps/index.jsx`, a line in `APPS`.

`src/demo/demo.js` stands in for the server with made-up data. When an API answer changes, change it there too.

## Things that cost time before

- `Err` must not get a `code` attribute: the request handler reads it as the HTTP status. A question for the page goes in `asks`.
- CSS class names are global. `.wide`, `.note`, `.side`, `.files`, `.code` have each collided once.
- Chrome's own debugging port lets every user of the server read our files, so it stays closed: Chrome listens on a pipe.
- nginx gives visitors with an unknown name to the site it reads first. Our file is named `zz-…` and is checked with `nginx -T` for that.
- A reload of nginx is not finished when the command returns.
