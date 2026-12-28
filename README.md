# Workspace (`ws`)

A personal panel on your own server: every project gets a folder, a tmux session and its own Claude Code, and you work on all
of them from your phone.

The whole product is one file, `ws.py`: Python 3.8 or newer with no packages, and the web page folded into it. It installs on
the same server that runs your live site, and it is built so that it does not touch the site's files or its database.

| | |
|---|---|
| **Version** | 2.0.1 |
| **State** | The code is ready and was tested on a throwaway server. It has not been installed on a real server yet |
| **Plan** | [MILESTONES.md](MILESTONES.md) |
| **Where things stand** | [PROGRESS.md](PROGRESS.md) |
| **Installing and using it** | [HANDOFF.md](HANDOFF.md) |
| **How the code is laid out, and the rules** | [CLAUDE.md](CLAUDE.md) |
| **Designs** | [docs/specs/](docs/specs/) |

## What it does

- **Projects:** each project is a folder in `~/projects` and a tmux session with Claude and a shell. Make one from a GitHub
  repository, start an empty one, or link a folder that exists.
- **Claude Code from the phone:** chat, questions, pictures and permissions. You can add more than one Claude account, and
  each project chooses its account.
- **git and GitHub:** the state of the repository, pull and push, CI results, and a runner of the project's own.
- **Servers:** add your production servers by ssh and link each one to its project, so that Claude knows where the app runs.
- **Monitor:** a check every minute from the panel and every 5 minutes from cron, and an alert on Telegram when a site is
  down or Claude is waiting for your answer.
- **A shared browser:** Chrome on the server. You see it in the panel and Claude uses it.
- **Files and a code editor, Claude's memory, and a store of tools** such as Node.js and Chrome.
- **Your own address with https:** one command. With nginx or Apache it adds one new file; with Caddy one file and one line.
  None of your own files is changed.
- **Getting in:** a password, Face ID or fingerprint, and a code from an app.
- **Arabic and English, light and dark,** and made for the phone first.

The panel is for one person: it has no users and no roles.

## Installing

All the steps are in [HANDOFF.md](HANDOFF.md). In short, on the server:

```bash
sudo adduser dev
sudo usermod -aG sudo dev
sudo install -o dev -g dev -m 755 ws.py /home/dev/ws.py
su - dev
python3 ws.py setup
```

Before you start: take a snapshot of the server and a copy of the database, and make sure that 1.5 GB of memory or more is
free (`free -h`, column `available`).

The ready file `ws.py` is on the [Releases page](https://github.com/ahmaddev27/ws-panel/releases), with its checksum.

## The main commands

Run them over ssh as the user `dev`. `ws help` lists all of them.

```bash
ws                                 # the projects and their state
ws new <name> [owner/repo]         # a new project
ws open <name>                     # go into the project's tmux session
ws stop <name>                     # stop a project
ws up                              # start everything that is switched on
ws domain panel.example.com        # set up the address (ws domain off removes it)
ws web restart                     # start the panel again
ws web passwd                      # change the panel's password
ws web signout                     # sign every device out of the panel
ws web devices                     # the devices that are signed in
ws web reset                       # locked out: a new password, and no other way in
ws autostart on                    # come back by itself after a reboot
ws doctor                          # what the server is missing
ws uninstall                       # remove the panel; your projects stay
```

## Lost phone

Before that day, keep the spare codes somewhere that is not the phone, and make sure you can reach the server over SSH
without the panel: from a computer or from the hosting company's console. `ws web reset` cannot be run from the panel's own
terminal when you are signed out.

1. From another device that is still signed in: Settings > Getting in > Signed-in devices > the phone's row > Sign out.
   Then remove the phone's Face ID key under Getting in.
2. With no other device: sign in with the password and a spare code, then do step 1.
3. With nothing but SSH: run `ws web reset`, sign in with the new password, add Face ID on the new phone, set up the code
   from an app again and save the new spare codes.
4. If the password or the authenticator app was on the phone, change the password and set up the code from an app again,
   also after steps 1 and 2.
5. A passkey usually lives in your Apple or Google account, not only in the phone. Remove the lost phone from that account
   before you add Face ID again; otherwise the lost phone receives the new key too.
6. If the phone was unlocked when it was taken, treat the server as entered: look at `~/.ssh/authorized_keys`, `crontab -l`
   and the tokens under `~/.ws`. A session is a shell; ending it does not undo what was done with it.
7. A sign-in that was not you: step 3, then step 6. Signing the device out is the fast first move (in that list, or
   `ws web signout`), but it is not enough: whoever signed in still holds the way in that was used.

## The code

| Place | What is there |
|---|---|
| `src/ws.py` | The whole server side: projects, tmux, accounts, git, monitoring, the browser, the address, the panel. Python with no packages |
| `src/ui/` | The page (Preact). One file for each screen in `apps/` |
| `src/demo/` | The demo, with made-up data |
| `build.mjs`, `pack.py` | Put everything into one file: `dist/ws.py` |
| `compare.py` | Says whether two `ws.py` files have the same content |
| `dev.sh` | Starts a second panel on the side, with its own settings and projects |
| `test/` | The tests. **Never run them on a live server** |
| `.github/workflows/build.yml` | Builds the file and checks it on GitHub, on every push; runs the tests; publishes a release for a tag |

## Developing

```bash
npm ci
npm run build             # makes dist/ws.py
python3 -m pyflakes src/ws.py
bash dev.sh               # try it on the side, at localhost:8790
python3 dist/ws.py setup  # install it: projects and settings stay
```

- **Build on Linux.** On Windows the build does not work as it is; the reasons and the fix are in
  [MILESTONES.md](MILESTONES.md), milestone M4.
- **`dev.sh` needs tmux:** run it on the server (from Terminal inside the panel) or on Linux.
- **The rules are in [CLAUDE.md](CLAUDE.md):** the server is live, every text exists in both languages, no new Python
  packages, and the phone comes first.

**Never run the tests in `test/` on a live server:** they rebuild users, the settings of nginx and Apache, and a database.
They refuse to start anywhere but on a machine made for them: the build check runs them on a machine that GitHub hosts
and throws away. See [test/README.md](test/README.md).

## Releases

The build check makes every release; nothing is uploaded by hand.

1. In a pull request, set `VERSION` in `src/ws.py` and `version` in `package.json` (and in `package-lock.json`:
   `npm version <number> --no-git-tag-version` sets both). Merge it.
2. Tag that commit of `main` and push the tag:

   ```bash
   git switch main && git pull
   git tag v<number>
   git push origin v<number>
   ```

3. Wait for the build check. It refuses a tag that is not on `main` or does not match the version, or a failing test, and
   otherwise publishes `ws.py` and `ws.py.sha256`.

**Check a download** (in the folder that has both files): `sha256sum -c ws.py.sha256` must print `ws.py: OK`.

**Rebuild a release** on Linux, with Node 24 and Python 3.13:

```bash
git switch --detach v<number>
npm ci && npm run build
python3 compare.py ~/Downloads/ws.py dist/ws.py
```

`compare.py` compares the Python part byte for byte and every embedded file after decompression. The checksums are equal too
when the zlib of your Python packs like the one of the build machine, which the release notes name. This holds for releases
made after 2.0.1.

## Plan and progress

- The plan and its tasks: [MILESTONES.md](MILESTONES.md).
- The state of every task, how it was checked, and a dated log: [PROGRESS.md](PROGRESS.md).
- Work on the code is tracked as [issues](https://github.com/ahmaddev27/ws-panel/issues), grouped by milestone.

## Security

Being signed in to the panel is a shell on the server. If you find a weakness, do not open a public issue: use
"Report a vulnerability" on the repository's Security tab. See [SECURITY.md](SECURITY.md).

## Licence

All rights reserved. The code is public to be read. It has no licence: it may not be used, changed or passed on without
the owner's permission.

## Licences of what is built in

Preact, CodeMirror and Phosphor Icons (MIT); the fonts Geist and IBM Plex Sans Arabic (SIL OFL 1.1).
