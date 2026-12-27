#!/usr/bin/env python3
"""Autostart and the owner's cron table: what is not ours stays, byte for byte.

Safe anywhere: `crontab` is a stand-in that keeps its table in a temp folder. The real cron table is never read or written.
Run it as `python3 checks/autostart.py`. It needs a POSIX system.
"""
import importlib.util
import os
import shutil
import stat
import sys
import tempfile
from pathlib import Path

STAND_IN = """#!/bin/sh
[ -n "$FAKE_WARN" ] && echo "warning: the stand-in says hello" >&2
case "$FAKE_MODE" in
  fail) echo "crontab: cannot reach the table" >&2; exit 2 ;;
  deny) echo "You (somebody) are not allowed to use this program (crontab)" >&2; exit 1 ;;
  slow) exec sleep 30 ;;
esac
case "$1" in
  -l) [ -f "$FAKE_TABLE" ] || { echo "no crontab for somebody" >&2; exit 1; }
      exec cat "$FAKE_TABLE" ;;
  -)  [ "$FAKE_MODE" = "nowrite" ] && { echo "crontab: cannot write" >&2; exit 1; }
      echo w >> "$FAKE_TABLE.writes"
      exec cat > "$FAKE_TABLE" ;;
esac
exit 64
"""

OWN = b"MAILTO=\"\"\n# caf\xe9, not UTF-8\n0 3 * * * /usr/local/bin/backup --all\n\n30 4 * * 0 /usr/local/bin/weekly\r\n*/10 * * * * php /srv/site/artisan schedule:run\n"

tmp = Path(tempfile.mkdtemp(prefix="ws-check-"))
table = tmp / "table"
(tmp / "bin").mkdir()
fake = tmp / "bin" / "crontab"
fake.write_text(STAND_IN)
fake.chmod(0o755)
os.environ.update(PATH="%s%s%s" % (tmp / "bin", os.pathsep, os.environ["PATH"]), WS_HOME=str(tmp / "home"), FAKE_TABLE=str(table))
if shutil.which("crontab") != str(fake):
    sys.exit("the stand-in is not the crontab that would run: stopping")

spec = importlib.util.spec_from_file_location("ws", str(Path(__file__).resolve().parent.parent / "src" / "ws.py"))
ws = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ws)

failed = []


def ok(name, cond):
    print("%s %s" % ("ok " if cond else "!! ", name))
    if not cond:
        failed.append(name)


def mode(m="", warn=""):
    os.environ["FAKE_MODE"], os.environ["FAKE_WARN"] = m, warn


def writes():
    p = Path(str(table) + ".writes")
    return len(p.read_text().split()) if p.exists() else 0


def refuses(on):
    try:
        ws.autostart_set(on)
    except ws.Err as e:
        return str(e), e.ar
    return None


TAG = ws.CRON_TAG.encode()

# no cron table yet
mode()
ok("no table: reads as off", not ws.autostart_on())
ws.autostart_set(False)
ok("no table, off: nothing is written", not table.exists())
ws.autostart_set(True)
got = table.read_bytes()
ok("no table, on: our two lines and nothing else", got.count(TAG) == 2 and got.count(b"\n") == 2 and got.endswith(b"\n"))
ok("no table, on: reads as on", ws.autostart_on())
ok("no table: no copy of an empty table", not ws.CRON_BEFORE.exists())
n = writes()
ws.autostart_set(True)
ok("on twice: the second writes nothing", writes() == n)
ws.autostart_set(False)
ok("off again: the table is empty", table.read_bytes() == b"" and not ws.autostart_on())

# the owner's own jobs, with a crontab that warns on every call
table.write_bytes(OWN)
mode(warn="yes")
ws.autostart_set(True)
got = table.read_bytes()
ok("own jobs, on: they come first, unchanged", got.startswith(OWN) and got[len(OWN):].count(TAG) == 2 and got.count(b"\n") == OWN.count(b"\n") + 2)
ok("own jobs, on: the warning is not in the table", b"stand-in" not in got)
ok("own jobs: the copy is the table as it was", ws.CRON_BEFORE.read_bytes() == OWN)
ok("own jobs: the copy is for the owner only", stat.S_IMODE(ws.CRON_BEFORE.stat().st_mode) == 0o600)
ws.autostart_set(False)
ok("own jobs, off: byte for byte as before", table.read_bytes() == OWN)
n = writes()
ws.autostart_set(False)
ok("own jobs, off twice: the second writes nothing", writes() == n)

# a last line without a line break is still a line
table.write_bytes(OWN[:-1])
ws.autostart_set(True)
ws.autostart_set(False)
ok("no final line break: the last job is kept", table.read_bytes() == OWN)

# a table that cannot be read is never written
for m in ("fail", "deny", "slow"):
    for on in (True, False):
        table.write_bytes(OWN)
        n = writes()
        mode(m)
        said = refuses(on)
        mode()
        name = "crontab %s, %s" % (m, "on" if on else "off")
        ok(name + ": refuses in both languages", bool(said) and said[0] != said[1])
        ok(name + ": the table is unchanged", table.read_bytes() == OWN and writes() == n)
mode("fail")
ok("crontab fail: reads as off, without an error", not ws.autostart_on())

# a table that cannot be written
table.write_bytes(OWN)
mode("nowrite")
said = refuses(True)
mode()
ok("cannot write: says so and names the copy", bool(said) and str(ws.CRON_BEFORE) in said[0] and str(ws.CRON_BEFORE) in said[1])
ok("cannot write: the table is unchanged", table.read_bytes() == OWN)

shutil.rmtree(str(tmp), ignore_errors=True)
print("\n%d failed" % len(failed) if failed else "\nall good")
sys.exit(1 if failed else 0)
