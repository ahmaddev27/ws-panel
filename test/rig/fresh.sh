#!/bin/bash
# run a command as the brand-new user, on a server image without a UTF-8 locale
exec runuser -u fresh -- env -i HOME=/home/fresh USER=fresh LOGNAME=fresh SHELL=/bin/bash TERM=xterm-256color LC_ALL=C WS_PORT=8791 PATH=/home/fresh/bin:/home/fresh/.local/bin:/usr/local/bin:/usr/bin:/bin TMUX_TMPDIR=/home/fresh "$@"
