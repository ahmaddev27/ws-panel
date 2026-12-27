#!/usr/bin/env python3
"""`ws domain` and the owner's Caddyfile: one line goes in and comes out, and everything else stays byte for byte.

Safe anywhere: the Caddyfile is in a temp folder, and `sudo`, `caddy` and `systemctl` are stand-ins. Nothing under /etc is
read or written, and no web server is asked anything. Run it as `python3 checks/caddyfile.py`. It needs a POSIX system.
"""
import importlib.util
import os
import shutil
import sys
import tempfile
from pathlib import Path

STAND_INS = {
    # a sudo that warns on every call
    "sudo": '#!/bin/sh\necho "sudo: unable to resolve host stand-in" >&2\n[ "$1" = "-v" ] && exit 0\nexec "$@"\n',
    "caddy": """#!/bin/sh
echo "$1" >> "$FAKE_LOG"
case "$1" in
  validate) grep -qs BROKEN "$3" "$(dirname "$3")/ws.caddy" && { echo "Error: adapting config: BROKEN" >&2; exit 1; }
            exit 0 ;;
  reload)   [ -n "$FAKE_NO_RELOAD" ] && exit 1
            cp "$FAKE_OURS" "$FAKE_LOG.read"
            exit 0 ;;
esac
exit 64
""",
    "systemctl": '#!/bin/sh\necho "$1" >> "$FAKE_LOG"\n[ -n "$FAKE_NO_RELOAD" ] && exit 1\ncp "$FAKE_OURS" "$FAKE_LOG.read"\nexit 0\n',
    # a tee that fails the way a full disk makes it fail: the file is emptied first
    "tee": '#!/bin/sh\n[ "$(basename "$1")" = "$FAKE_NO_TEE" ] && { : > "$1"; exit 1; }\nexec "$REAL_TEE" "$@"\n',
}

SITES = b"# caf\xe9, not UTF-8\nexample.org {\r\n\troot * /srv/site\n\tfile_server\n}\n"
PACKAGED = b"# The Caddyfile is an easy way to configure your Caddy web server.\n:80 {\n\troot * /usr/share/caddy\n}\n"

os.environ["REAL_TEE"] = shutil.which("tee") or sys.exit("no tee here")
tmp = Path(tempfile.mkdtemp(prefix="ws-check-"))
(tmp / "bin").mkdir()
for name, text in STAND_INS.items():
    (tmp / "bin" / name).write_text(text)
    (tmp / "bin" / name).chmod(0o755)
log = tmp / "log"
os.environ.update(PATH="%s%s%s" % (tmp / "bin", os.pathsep, os.environ["PATH"]), WS_HOME=str(tmp / "home"), FAKE_LOG=str(log))
for name in STAND_INS:
    if shutil.which(name) != str(tmp / "bin" / name):
        sys.exit("the stand-in is not the %s that would run: stopping" % name)

spec = importlib.util.spec_from_file_location("ws", str(Path(__file__).resolve().parent.parent / "src" / "ws.py"))
ws = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ws)

main, ours = tmp / "Caddyfile", tmp / "ws.caddy"
before, off = Path(str(main) + ".before-ws"), Path(str(main) + ".ws-off")
ws.CADDY_MAIN, ws.CADDY_OURS = str(main), str(ours)
os.environ["FAKE_OURS"] = str(ours)
read = Path(str(log) + ".read")  # the panel's file as it was when Caddy was asked to read its settings
os.geteuid = lambda: 1000  # so that every root command goes through the sudo that warns
LINE = ws.caddy_line()
failed = []


def ok(name, cond):
    print("%s %s" % ("ok " if cond else "!! ", name))
    if not cond:
        failed.append(name)


def start(text=None):
    for p in (main, ours, before, off, log, read):
        if p.exists():
            p.unlink()
    if text is not None:
        main.write_bytes(text)
        main.chmod(0o640)
    for k in ("FAKE_NO_RELOAD", "FAKE_NO_TEE"):
        os.environ.pop(k, None)


def refuses(f, *a):
    try:
        f(*a)
    except ws.Err as e:
        return str(e)
    return ""


def asked(word):
    return log.exists() and word in log.read_text().split()


# Caddy already serves the owner's sites
start(SITES)
ws.caddy_on("panel.example.org", "caddy")
ok("on: the file is the owner's, then our line", main.read_bytes() == SITES + b"\n" + LINE + b"\n")
ok("on: the copy is the first state, and its mode", before.read_bytes() == SITES and (before.stat().st_mode & 0o777) == 0o640)
ok("on: the panel has its own file", b"panel.example.org" in ours.read_bytes() and b"sudo" not in ours.read_bytes())
ws.caddy_on("panel.example.org", "caddy")
ok("on twice: one line of ours", main.read_bytes().count(LINE) == 1 and before.read_bytes() == SITES)
log.unlink()
ws.caddy_off()
ok("off: byte for byte the first state, and its mode", main.read_bytes() == SITES and (main.stat().st_mode & 0o777) == 0o640)
ok("off: what Caddy read no longer had the panel in it", read.read_text() == ws.CADDY_OFF)
ok("off: our files and the copies are gone", not ours.exists() and not before.exists() and not off.exists())
ok("off: Caddy checked the file and was asked to read it", asked("validate") and asked("reload"))

# a last line without a line break
start(SITES[:-1])
ws.caddy_on("panel.example.org", "caddy")
ok("no final line break, on: the copy is the first state", before.read_bytes() == SITES[:-1])
ws.caddy_off()
ok("no final line break, off: nothing lost", main.read_bytes() == SITES)

# a file that version 2.0 wrote, and our line moved by the owner
start(SITES.rstrip(b"\n") + b"\n\n" + LINE + b"\n")
ours.write_bytes(b"old\n")
ws.caddy_off()
ok("a file of version 2.0: off gives the sites back", main.read_bytes() == SITES)
start(LINE + b"\n" + SITES)
ours.write_bytes(b"old\n")
ws.caddy_off()
ok("our line at the top: off takes out that line only", main.read_bytes() == SITES)

# Caddy refuses the result
start(SITES + b"# BROKEN\n")
said = refuses(ws.caddy_on, "panel.example.org", "caddy")
ok("on, a Caddyfile with a problem: refuses first", "nothing was changed" in said and main.read_bytes() == SITES + b"# BROKEN\n" and not ours.exists())
start(SITES)
ours.write_bytes(b"earlier\n")
said = refuses(ws.caddy_on, "BROKEN.example.org", "caddy")
ok("on, Caddy refuses the new file: says so", "back as it was" in said)
ok("on, Caddy refuses the new file: both files are back", main.read_bytes() == SITES and ours.read_bytes() == b"earlier\n")
start(SITES + b"# BROKEN\n\n" + LINE + b"\n")
ours.write_bytes(b"old\n")
ws.caddy_off()
ok("off, Caddy refuses the result: the Caddyfile is as it was", main.read_bytes() == SITES + b"# BROKEN\n\n" + LINE + b"\n" and not off.exists())
ok("off, Caddy refuses the result: our file says nothing, and no reload", ours.read_text() == ws.CADDY_OFF and not asked("reload"))

# a write that fails halfway, as on a full disk
start(SITES)
os.environ["FAKE_NO_TEE"] = "Caddyfile"
said = refuses(ws.caddy_on, "panel.example.org", "caddy")
ok("on, the write fails: says so, and the file is back", "back as it was" in said and main.read_bytes() == SITES and not ours.exists())
start(b"")
before.write_bytes(SITES)
ws.caddy_on("panel.example.org", "caddy")
ok("on, an emptied Caddyfile next to a copy: the copy is not overwritten", before.read_bytes() == SITES)
start(SITES)
ws.caddy_on("panel.example.org", "caddy")
os.environ["FAKE_NO_TEE"] = "Caddyfile"
with_line = main.read_bytes()
ws.caddy_off()
ok("off, the write fails: the file is back, and our file says nothing", main.read_bytes() == with_line and ours.read_text() == ws.CADDY_OFF and not off.exists())

# a line of the owner's that reads every *.caddy file
start(b"import *.caddy\n" + SITES)
ws.caddy_on("panel.example.org", "caddy")
ws.caddy_off()
ok("off, with `import *.caddy`: our file stays and says nothing", main.read_bytes() == b"import *.caddy\n" + SITES and ours.read_text() == ws.CADDY_OFF and read.read_text() == ws.CADDY_OFF)

# Caddy itself is gone, and ws runs as root
start(SITES)
ws.caddy_on("panel.example.org", "caddy")
with_line = main.read_bytes()
os.rename(str(tmp / "bin" / "caddy"), str(tmp / "caddy.away"))
if shutil.which("caddy"):
    print("--  a real caddy is installed here: the case without one is skipped")
else:
    ws.caddy_off()
    ok("off, no caddy: the Caddyfile is untouched and our file says nothing", main.read_bytes() == with_line and ours.read_text() == ws.CADDY_OFF)
os.rename(str(tmp / "caddy.away"), str(tmp / "bin" / "caddy"))

# the reload fails
start(SITES)
ws.caddy_on("panel.example.org", "caddy")
os.environ["FAKE_NO_RELOAD"] = "1"
ws.caddy_off()
ok("off, no reload: the file is without our line", main.read_bytes() == SITES)
ok("off, no reload: both copies are kept", before.read_bytes() == SITES and off.exists())

# the file that comes with the package, and no file at all
start(PACKAGED)
ws.caddy_on("panel.example.org", "")
ok("the packaged example: replaced, and a copy is kept", main.read_bytes().endswith(LINE + b"\n") and b":80" not in main.read_bytes() and before.read_bytes() == PACKAGED)
ws.caddy_off()
ok("the packaged example, off: our file says nothing", ours.read_text() == ws.CADDY_OFF and LINE in main.read_bytes())
start()
ws.caddy_on("panel.example.org", "")
ok("no Caddyfile: one is made, and no copy", main.read_bytes() == b"\n" + LINE + b"\n" and not before.exists())
start()
said = refuses(ws.caddy_on, "BROKEN.example.org", "")
ok("no Caddyfile, Caddy refuses: nothing is left", bool(said) and not main.exists() and not ours.exists())

# a Caddyfile that cannot be read is not written
start(SITES)
main.chmod(0)
if os.access(str(main), os.R_OK):
    print("--  running as root: the unreadable file is skipped")
else:
    said = refuses(ws.caddy_on, "panel.example.org", "caddy")
    main.chmod(0o644)
    ok("cannot read: refuses and writes nothing", "nothing was changed" in said and not ours.exists() and main.read_bytes() == SITES)

shutil.rmtree(str(tmp), ignore_errors=True)
print("\n%d failed" % len(failed) if failed else "\nall good")
sys.exit(1 if failed else 0)
