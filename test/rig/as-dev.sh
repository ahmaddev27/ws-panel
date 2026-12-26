#!/bin/bash
# run a command as the test user with a login-like environment
exec runuser -u dev -- env -i HOME=/home/dev USER=dev LOGNAME=dev SHELL=/bin/bash TERM=xterm-256color LANG=C.UTF-8 WS_TG_API=http://127.0.0.1:9911 PATH=/home/dev/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin TMUX_TMPDIR=/home/dev/sock "$@"
