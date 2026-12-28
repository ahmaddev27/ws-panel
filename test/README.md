# Tests

**Only for a machine that you can throw away.** They rebuild the users `dev` and `fresh`, the settings of nginx and Apache, and a
PostgreSQL database. They refuse to start unless `WS_THROWAWAY=yes`.

They expect Ubuntu 24.04, root, this source in `/home/claude/ws`, and: tmux, nginx, apache2, caddy, postgresql, sshd on port 2222,
Playwright with Chromium, and the real `claude` program (its path is in `rig/claude`). GitHub, Let's Encrypt, Telegram and Claude's API
are stand-ins in `rig/`.

The build check runs them on every pull request, on a push to `main` or to a `v*` tag, and when it is started by hand, in a
plain `ubuntu:24.04` container on a runner that GitHub hosts; `.github/test-machine.sh` sets it up. `door1.py` needs the address that `live1.py` sets up (after `rig/live.sh`).

| Script | What it checks |
|---|---|
| `all.sh [tmux]` | the engine: `t1` to `t4`, `n1` (files, memory, numbers, languages, codes), `n2` (a live folder), `n3` (other users kept out) |
| `first.py [python] [tmux]` | the very first run and a first day's work, from a phone, in Arabic, from the packed file |
| `screens1.py` | every screen, two languages, light and dark, phone and computer |
| `browser1.py`, `mcp1.py` | the shared browser, for the person and for Claude |
| `live1.py` | installation next to a live site and database that are being used all the time |
| `web1.py` | the panel's address on 14 layouts of nginx and Apache: visitors of the live site must notice nothing |
| `door1.py` | sign-in over https: password, passkey, forged and replayed answers, uploads |
