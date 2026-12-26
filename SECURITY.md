# Security

Being signed in to the panel is a shell on the server it runs on. Treat a weakness in sign-in, in the address set-up or in
the shared browser as a weakness of the whole server.

## Reporting a weakness

Do not open a public issue. Use **Report a vulnerability** on the
[Security tab](https://github.com/ahmaddev27/ws-panel/security/advisories/new) of this repository. The report stays private
until a fix is released.

Say what you did, what happened, and which version of `ws.py` it was (`ws help` prints it).

## What goes where

- A weakness, with the way to use it: a private security advisory, as above.
- The work that fixes it: an issue, worded by what changes, without the way in.
- Nothing about a real server goes into this repository: no address, domain, IP, user name or secret, in files, issues,
  comments or commit messages.

## What the panel does not promise

- It is for one person. Every project, every script and every Claude session runs as the same Unix user as the panel and can
  read the panel's settings.
- A person who is signed in can do everything that user can do. Ending a session does not undo what was done with it.
