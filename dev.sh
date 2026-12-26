#!/bin/bash
# Try a change next to the panel that you use. This one has its own settings, projects, tmux and port, so nothing of the real one is touched.
#   ./dev.sh          start it (8790, or ./dev.sh 8795)
#   ./dev.sh stop     close it and everything it opened
cd "$(dirname "$0")" || exit 1
export WS_HOME=$HOME/.ws-dev WS_ROOT=$HOME/projects-dev TMUX_TMPDIR=$HOME/.ws-dev/tmux WS_CHROME_PORT=9433
unset TMUX
[ "$1" = stop ] && { tmux kill-server 2>/dev/null; pkill -u "$(id -u)" -f "^python3 dist/ws.py web" ; echo "stopped"; exit 0; }
export WS_PORT=${1:-8790}
mkdir -p "$TMUX_TMPDIR" "$WS_ROOT" && chmod 700 "$WS_HOME"
[ -f dist/ws.py ] || npm run build || exit 1
[ -f "$WS_HOME/panel.json" ] || python3 dist/ws.py web passwd || exit 1
echo "Open http://localhost:$WS_PORT in the panel's Browser. Ctrl-C closes this one."
exec python3 dist/ws.py web
