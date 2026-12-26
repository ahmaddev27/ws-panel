#!/bin/bash
[ "$WS_THROWAWAY" = yes ] || { echo "Only for a machine that you can throw away: these tests rebuild users, web server settings and a database. If this is one: export WS_THROWAWAY=yes"; exit 1; }
# brand-new user again, with the packed file, an old tmux ($1) and a server that has no UTF-8 locale
T=${1:-/opt/tmux-3.2a/bin/tmux}
for s in /home/fresh/tmux-*/default; do runuser -u fresh -- env TMUX_TMPDIR=/home/fresh $T kill-server 2>/dev/null; done
pkill -u fresh; sleep 1; pkill -9 -u fresh
runuser -u fresh -- crontab -r 2>/dev/null
rm -rf /home/fresh/.ws /home/fresh/projects /home/fresh/.claude /home/fresh/.claude.json /home/fresh/.gitconfig /home/fresh/tmux-* /home/fresh/.ssh /home/fresh/.config
install -o fresh -g fresh -m 755 /home/claude/ws/dist/ws.py /home/fresh/.local/bin/ws
install -o fresh -g fresh -m 755 /home/claude/ws/test/rig/gh /home/fresh/bin/gh
ln -sfn $T /home/fresh/bin/tmux
