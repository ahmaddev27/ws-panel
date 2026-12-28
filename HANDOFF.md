# Handoff: the Workspace on your server

> This is the handoff that came with version 2.0, translated from Arabic. Two things have changed since it was written: the
> source that it calls `ws-source.zip` is this repository, and the ready file `ws.py` is on the
> [Releases page](https://github.com/ahmaddev27/ws-panel/releases). The Arabic original is in the history of this file
> (commit `a68ee91`).

## What you have

| File | What it is |
|---|---|
| `ws.py` | The whole tool in one file. This is the only file that you upload to the server |
| `ws-source.zip` | The full code, so that you can keep developing the tool |
| `HANDOFF.md` | This file |

## 1. Before you install

- **Backup:** Take a snapshot of the server from the hosting company's control panel, and a copy of the database. The tool does
  not touch them, but this way you work without worry.
- **System:** Ubuntu 20.04 or newer, or Debian 11 or newer.
- **Memory:** Claude Code officially asks for 4 GB. See how much is free on your server with the command `free -h`, in the
  column `available`. Each open project takes about 200 MB when it is idle, and more when it is working. The shared browser
  takes about 500, and it closes by itself if you do not use it for half an hour.
- If less than 1.5 GB is free, do not install the tool on the site's server. Put it on a second, small VPS, and let Claude go
  from there into the site's server over ssh when you want.

## 2. Upload the file

**From the phone:** Open an SSH app that has SFTP (for example Termius), connect to the server, and upload `ws.py` to your
user's home folder.

If the app asks for a subscription for SFTP, there is another way, from the browser: create a temporary public repo on GitHub,
upload `ws.py` to it (the file holds no secrets), download it to the server with this line, and then delete the repo:

```bash
curl -LO https://raw.githubusercontent.com/USER/REPO/main/ws.py
```

**From a computer:**

```bash
scp ws.py USER@SERVER:~
```

## 3. Install it

Connect to the server over ssh, and run these lines from the folder that holds the file:

```bash
sudo adduser dev
sudo usermod -aG sudo dev
sudo install -o dev -g dev -m 755 ws.py /home/dev/ws.py
su - dev
python3 ws.py setup
```

If you are signed in as root and you see that `sudo` is not found, install it first: `apt install sudo`

Why a new user named `dev`? So that the files of your site stay with their own user, and because every `sudo` command needs a
password, and Claude does not know it. Choose a strong password, and do not write it to Claude in the conversation.

The setup asks you, in this order:

1. Install the missing packages (`tmux`, `git` and `gh`) with apt now? Type `y`. If a package that you already have would
   change, the setup stops and asks you.
2. Install Claude Code with Anthropic's installer now? `y`
3. Choose a password for the web panel. Make it long, and different from the password of the server.
4. Start everything by itself after a reboot, and check on it every 5 minutes? `y`
5. What address should it have? This is the next step.

## 4. The domain

When the setup asks you `Address:`, write a new name under your domain, for example `panel.example.com`. It shows you one
record, which you add at the place where you bought the domain:

| Type | Name | Value |
|---|---|---|
| A | panel | The IP of the server. The setup shows it to you, ready |

- **Add this record only.** Do not change any record that is already there, because those are for your site.
- If your domain is on Cloudflare, set the new record to "DNS only" (the grey cloud).

The setup waits until the domain reaches the server, and then it prepares https by itself. Open `https://panel.example.com` on
your phone, and from the browser's menu add it to the home screen.

## 5. What the tool touches on the server

| Thing | What happens to it |
|---|---|
| The files of your site | Nothing |
| The database | Nothing. The tool never connects to it |
| nginx or Apache | One new file named `zz-ws-panel.conf`. It is checked before it takes effect, and after that comes a reload, without a restart. Not one of your files changes. On Apache, a few modules for the proxy are also turned on |
| The https certificate | A small folder `/var/www/ws-acme`, and the program `certbot` if you do not have it |
| Caddy | One new file, and one line at the end of the `Caddyfile`. Your old copy stays next to it |
| Docker holds ports 80 and 443 | The tool changes nothing. It gives you the values, and you add them in your own proxy |
| Ports | The panel listens inside the server only. If `ufw` is running, the tool opens 80 and 443 |
| The files of the tool | `/home/dev/.ws`, `/home/dev/projects` and `/home/dev/.local/bin/ws` |

If nginx or Apache does not accept the file, or the certificate does not arrive, the tool removes the file and puts everything
back as it was.

**Protection during work:**

- Claude must ask you before `ssh`, `sudo`, `systemctl`, Docker, database commands and migrations, even in automatic mode.
- If the memory runs out, Linux closes Claude before your site. And if little memory is free, the tool does not open a new
  project.
- If you link the folder of a live site as a project, the tool warns you first and puts no file in that folder, and Claude
  shows you every change before it saves it.

This protection is strong, but it is not a wall. A script with a command hidden inside it can pass if you approve it without
reading it. For this reason:

- Work on a copy from GitHub, not on the folder of the site itself.
- Do not put the real password of the database in the `.env` file of the development project. Create a test database.

## 6. The first quarter of an hour from the phone

The panel opens in English. The translation button at the top switches it to Arabic, and it also has light and dark. Settings,
Store and Servers are inside "More".

1. **Settings → Getting in:** Add Face ID or your fingerprint, and after that "Code from an app". This is the most important
   step, because the panel is open to the internet.
2. **Settings → Claude accounts:** Sign in with your subscription. For a second account press "Add account", and each project
   chooses its account.
3. **Settings → GitHub:** Connect your account.
4. **New project:** Choose the repo, and the panel opens a tmux session for it, with Claude and Shell.
5. **Servers:** Add your production servers, put your key on them, and fill in "What runs on it" so that Claude knows where
   the app is. After that, link each server to its project.
6. **Store → Tools:** Install Node.js and Chrome if you want the shared browser.
7. **Monitor → Alerts on Telegram:** So that you get a message if a site goes down or Claude is waiting for your answer.

If you close the phone or the panel goes off, the sessions keep running on the server.

## 7. Commands that you will need

They run over ssh, as the user `dev`:

```bash
ws                                 # the state of the projects
ws open shop                       # go into the tmux session of the project
ws web restart                     # start the panel again
ws web passwd                      # you forgot the password
ws web signout                     # sign every device out of the panel
ws web devices                     # the devices that are signed in
ws web reset                       # lost phone and no spare codes: start again with a new password
ws doctor                          # what the server is missing
ws domain panel.example.com        # set the address or change it
ws domain off                      # take the panel off the internet
ws stop shop                       # turn off a project
```

**The panel does not open?** Run `ws web restart`. The reason is written in `tmux attach -t ws-panel`.

**Do you want to stop all of it immediately?** Run these three lines. The site is not affected:

```bash
ws autostart off
ws domain off
tmux kill-server
```

To bring it back, run `ws autostart on`, `ws up` and `ws domain panel.example.com`.

## 8. Update or remove

**Update:** Upload the new `ws.py` and run the same command, `python3 ws.py setup`. The projects and the settings stay.

**Remove all of it:** From a plain ssh login, not from inside tmux:

```bash
ws uninstall
```

It removes the panel, its address and its settings. `~/projects` and the main Claude account stay.

## 9. How to keep developing it

1. From the panel: New project → Empty, and name it `workspace`.
2. From "Files" upload `ws-source.zip`, and from the Terminal (it needs Node.js from the Store):

```bash
python3 -m zipfile -e ws-source.zip .
npm ci && npm run build
```

3. Talk with Claude in the same project. The file `CLAUDE.md` explains the code and the rules to it from the first conversation.
4. Try the change on the side, without touching the panel that you are using:

```bash
bash dev.sh
```

It runs on `localhost:8790` with its own settings and projects. Open it from "Browser" inside the panel.

5. Do you like it? Install it: `python3 dist/ws.py setup`

**Where everything is in the code:**

| Place | What is there |
|---|---|
| `src/ws.py` | The whole server: projects, tmux, accounts, git, monitoring, the browser, the domain. Python without any library |
| `src/ui/` | The interface (Preact). Each screen is one file inside `apps/` |
| `src/demo/` | The demo version, with made-up data |
| `build.mjs`, `pack.py` | They put everything together into `dist/ws.py` |
| `test/` | The tests. **They must never run on a live server**, because they rebuild nginx and a database. They lock themselves, except on a test machine |

## 10. What was tested and what was not

**Really tested, on a test server with Ubuntu 24.04:**

- The install next to a real nginx with an https site on it, and a real PostgreSQL, both with requests on them the whole time:
  not one request failed, no restart, and only one new file.
- 14 different setups of nginx and Apache, and next to Caddy: the visitors of the site see the same thing before, during and
  after.
- This file itself: I followed its steps letter by letter as a new user, from the start of the install to the removal.
- All the screens in Arabic and English, light and dark, at the size of a phone and of a computer.
- The real Claude Code (2.1.358) with chat, questions, images and permissions, but with a fake answer in place of the real
  servers.
- The fingerprint, the code from the app, the lock after wrong attempts, the shared browser, the upload of large files.
- That a second user on the same server, for example the user of the site if someone breaks into it, cannot get into the shared
  browser.
- Python 3.8 and 3.13, and tmux from 3.0 to 3.4.

**Not tested, and you are the first one to try it:**

- A real Claude subscription, and the sessions showing in the Claude app on the phone.
- The install of Claude Code itself in the setup: it uses the official script of Anthropic, but the network of the test machine
  did not let me download it from there. I tried with a copy that was already there.
- A real Let's Encrypt certificate. I tried all the steps with a test certificate.
- A real GitHub: pull, push and the runner were tested on a fake GitHub.
- A real Telegram, a full reboot of a real server, and a real iPhone.
- A site that opens over IPv6: the code takes it into account, but I had no IPv6 to try it on.
- The command `systemctl reload` itself: the test machine has no systemd, so I used the direct reload command of nginx and
  Apache.

**Known limits:**

- Some sites, for example the Google sign-in, can refuse the shared browser, because Chrome announces that a program controls
  it. Sign in to them from your phone.
- The panel is for one person. There are no users and permissions.
- If you use a hosting panel such as aaPanel or Plesk, the tool does not change its settings. It gives you the values, and you
  add them.
