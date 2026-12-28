#!/usr/bin/env python3
"""The editor's save: the file keeps its owner, group and mode.

Safe anywhere: everything is in a temp folder. Run it as `python3 checks/files.py`, as root or not. It needs a POSIX
system. What the current user cannot arrange (a file of another user, a refused chown) is patched into `os`.
"""
import contextlib
import importlib.util
import os
import shutil
import stat
import sys
import tempfile
import types
from pathlib import Path

tmp = Path(os.path.realpath(tempfile.mkdtemp(prefix="ws-check-")))
os.environ.update(HOME=str(tmp), WS_HOME=str(tmp / "home"), WS_ROOT=str(tmp / "projects"))
spec = importlib.util.spec_from_file_location("ws", str(Path(__file__).resolve().parent.parent / "src" / "ws.py"))
ws = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ws)

failed = []


def ok(name, cond):
    print("%s %s" % ("ok " if cond else "!! ", name))
    if not cond:
        failed.append(name)


@contextlib.contextmanager
def patched(owner, name, new):
    old = getattr(owner, name)
    setattr(owner, name, new)
    try:
        yield
    finally:
        setattr(owner, name, old)


def made(name, mode=0o640):
    p = tmp / name
    p.write_text("old\n")
    os.chmod(str(p), mode)
    return p


def facts(p):
    st = os.stat(str(p))
    return st.st_uid, st.st_gid, stat.S_IMODE(st.st_mode)


def saved(p, text="new\n"):
    """Save, and say whether a new file took the old one's place."""
    before = os.stat(str(p)).st_ino
    ws.fs_write(str(p), text, "")
    ok("  %s: the text is saved and no temporary file is left" % p.name,
       p.read_text() == text and not list(tmp.glob(".*.tmp")))
    return os.stat(str(p)).st_ino != before


def owned_by(target, uid, gid):
    """os.stat that reports another owner for one file."""
    real = os.stat

    def fake(path, *a, **kw):
        st = real(path, *a, **kw)
        if str(path) != str(target):
            return st
        seen = {k: getattr(st, k) for k in ("st_mode", "st_size", "st_mtime", "st_mtime_ns", "st_ino", "st_dev")}
        return types.SimpleNamespace(st_uid=uid, st_gid=gid, **seen)

    return patched(os, "stat", fake)


# ---- the same owner: nothing to change
p = made("own")
asked = []
with patched(os, "chown", lambda *a: asked.append(a)):
    ok("own file: replaced, without a chown", saved(p) and not asked and facts(p)[2] == 0o640)

# ---- another owner and group, as far as this user can arrange it for real
others = [g for g in os.getgroups() if g != os.getegid()]
if os.geteuid() == 0:
    owner, mode = (4321, 4322), 0o6750  # set-id bits: lost if the mode is set before the owner
else:
    owner, mode = (os.geteuid(), others[0] if others else -1), 0o660
if owner[1] < 0:
    print("--  no second group for this user: the real change of group is left to the patched cases")
else:
    p = made("theirs")
    os.chown(str(p), *owner)
    os.chmod(str(p), mode)
    ok("another group: replaced by a new file", saved(p))
    ok("another group: same owner, group and mode after the save", facts(p) == owner + (mode,))

# ---- chown allowed (patched): the new file gets both before it takes the old one's place
p = made("given", 0o6750)
asked = []


def chown(path, uid, gid):
    asked.append((os.path.dirname(path), path != str(p), uid, gid))
    os.chmod(path, 0o750)  # the kernel clears set-id bits here


with owned_by(p, 4321, 4322), patched(os, "chown", chown):
    ok("chown allowed: a new file takes its place", saved(p))
ok("chown allowed: the new file got the old owner and group", asked == [(str(tmp), True, 4321, 4322)])
ok("chown allowed: the mode is set after the owner", facts(p)[2] == 0o6750)


# ---- chown refused (patched): written in place, so the file stays whose it was
def refused(*a):
    raise PermissionError(1, "Operation not permitted")


for name, who in (("another-owner", (4321, os.getegid())), ("another-group", (os.geteuid(), 4322))):
    p = made(name)
    with owned_by(p, *who), patched(os, "chown", refused):
        ok("%s, chown refused: written in place" % name, not saved(p))
    ok("%s, chown refused: the mode stays" % name, facts(p)[2] == 0o640)

# ---- a new file
p = tmp / "fresh"
ws.fs_write(str(p), "hi\n", "")
ok("a new file is made", p.read_text() == "hi\n")

shutil.rmtree(str(tmp), ignore_errors=True)
print("\n%d failed" % len(failed) if failed else "\nall good")
sys.exit(1 if failed else 0)
