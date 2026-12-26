#!/bin/bash
# Everything that needs no web server: all.sh [another tmux to test with]
[ "$WS_THROWAWAY" = yes ] || { echo "Only for a machine that you can throw away: these tests rebuild users, web server settings and a database. If this is one: export WS_THROWAWAY=yes"; exit 1; }
cd /home/claude/ws; . test/rig/env.sh; T=$1; O=/tmp/reg-$(basename $(dirname $(dirname ${T:-/usr/usr/tmux})))
pgrep -f mock_api.py >/dev/null || { (cd test/rig && exec setsid nohup python3 mock_api.py) >/tmp/mock.out 2>&1 & }
pgrep -f "http.server 5511" >/dev/null || { (cd test/rig/site && exec setsid nohup runuser -u dev -- python3 -m http.server 5511 --bind 127.0.0.1) >/dev/null 2>&1 & }
rm -f /tmp/gh-approve /tmp/gh-out; bash test/rig/setup.sh >/dev/null 2>&1; [ -n "$T" ] && ln -sfn $T /home/dev/bin/tmux
$R/as-dev.sh tmux -V
python3 - <<'PY'
import pexpect
c=pexpect.spawn("/home/claude/ws/test/rig/as-dev.sh",["python3","/home/claude/ws/src/ws.py","web","passwd"],timeout=20,encoding="utf-8")
while True:
    i=c.expect(["[Pp]assword.*: ","[Aa]gain.*: ",pexpect.EOF])
    if i==2: break
    c.sendline("panel-pass-1")
PY
$W new clinic.site dev-user/clinic.site >/dev/null 2>&1; $W new shop dev-user/shop-api >/dev/null 2>&1; $W web restart; sleep 9
for t in t1 t2 t2b t3 t4 n1 n2 n3; do
  python3 test/$t.py > $O-$t.log 2>&1; echo "$t   pass: $(grep -c '^PASS' $O-$t.log)  fail: $(grep -c '^FAIL ' $O-$t.log)"; grep -E "^FAIL |Traceback|^[A-Za-z]*Error" $O-$t.log | cut -c1-260 | head -12; $W web restart >/dev/null 2>&1; sleep 1
done
