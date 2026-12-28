#!/usr/bin/env python3
"""Files: the editor's save keeps the owner, group and mode, and "Download as zip" looks before it writes.

Safe anywhere: everything is in a temp folder. Run it as `python3 checks/files.py`, as root or not. It needs a POSIX
system. What cannot be arranged here (a file of another user, a refused chown, a full disk) is patched in.
"""
import collections
import contextlib
import errno
import gc
import importlib.util
import io
import os
import shutil
import stat
import sys
import tempfile
import types
import zipfile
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
    p.write_bytes(b"old\n")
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

# ---- in place, with a text of another length
def in_place(p, text="new\n"):
    with owned_by(p, 4321, os.getegid()), patched(os, "chown", refused):
        ws.fs_write(str(p), text, "")


def refusal(fn, *a):
    try:
        fn(*a)
    except ws.Err as e:
        return e


for name, text in (("longer", "a longer text than before\n"), ("shorter", "n\n")):
    p = made(name)
    in_place(p, text)
    ok("in place, %s: exactly the new text" % name, p.read_text() == text)


def no_room(*a):
    raise OSError(errno.ENOSPC, "No space left on device")


if hasattr(os, "posix_fallocate"):
    p = made("full")

    def part_reserved(fd, start, size):
        os.ftruncate(fd, size)  # a reservation that got part of the way
        no_room()

    with patched(os, "posix_fallocate", part_reserved):
        e = refusal(in_place, p, "a longer text than before\n")
    ok("in place on a full disk: refused in both languages", e is not None and str(e) != e.ar)
    ok("in place on a full disk: the old text and length stay", p.read_bytes() == b"old\n")


def locked_file(path, mode="r", *a, **kw):
    if mode == "r+b":
        raise PermissionError(errno.EACCES, "Permission denied")
    return open(path, mode, *a, **kw)


ws.open = locked_file  # root may open anything, so the refusal is patched in
p = made("read-only")
e = refusal(in_place, p)
ok("a read-only file of another user: says so in both languages",
   e is not None and "another user" in str(e) and "مستخدم ثاني" in e.ar and p.read_text() == "old\n")
del ws.open

# ---- the new file cannot be written
p = made("no-room")


def full_file(fd, *a):
    os.close(fd)
    no_room()


with patched(os, "fdopen", full_file):
    e = refusal(ws.fs_write, str(p), "new\n", "")
ok("the disk fills while writing: refused, the old file stays", e is not None and p.read_text() == "old\n")
ok("the disk fills while writing: no temporary file is left", not list(tmp.glob(".*.tmp")))

# ---- a new file
p = tmp / "fresh"
ws.fs_write(str(p), "hi\n", "")
ok("a new file is made", p.read_text() == "hi\n")

# ---- download as zip
temp = tmp / "temp"
temp.mkdir()
tempfile.tempdir = str(temp)
Usage = collections.namedtuple("Usage", "total used free")


def folder(name, **files):
    """A folder with files of these sizes (sparse: they take no room)."""
    p = tmp / name
    p.mkdir(parents=True)
    for f, size in files.items():
        with open(str(p / f), "wb") as h:
            h.truncate(size)
    return p


def download(p, **q):
    """Handler.zip without a socket: what it replied, the archive it sent, or the refusal."""
    got = types.SimpleNamespace(body=None, names=None, size=0, error=None)

    def send_file(path, *a):
        with zipfile.ZipFile(io.BytesIO(path.read_bytes())) as z:
            got.names, got.size = sorted(z.namelist()), path.stat().st_size
            ok("  the archive opens", z.testzip() is None)

    me = types.SimpleNamespace(send_file=send_file, reply=lambda code, body: setattr(got, "body", (code, body)))
    try:
        ws.Handler.zip(me, dict(q, path=str(p)))
    except ws.Err as e:
        got.error = e.with_traceback(None)  # a kept traceback keeps the archive object alive
    return got


def left():
    return sorted(x.name for x in temp.iterdir())


def room(free, total=1 << 40):
    return patched(shutil, "disk_usage", lambda path: Usage(total, total - free, free))  # a real disk cannot be filled here


small = folder("small", a=10, b=20)
(small / "node_modules").mkdir()
(small / "node_modules" / "x").write_text("x")
with room(1 << 40):
    d = download(small)
ok("a small folder downloads, without node_modules", d.error is None and d.names == ["small/a", "small/b"])
ok("a small folder: nothing is left in the temp folder", left() == [])

big = folder("big", a=2 << 20, b=(1 << 20) - 100)
with room(1 << 40), patched(ws, "MAX_ZIP", 2 << 20):
    for q in ({}, {"check": "1"}):
        e = download(big, **q).error
        ok("above the limit (%s): refused, and both languages name the size" % (q or "download"),
           e is not None and "3 MB" in str(e) and "3 ميجا" in e.ar and str(e) != e.ar)
ok("above the limit: nothing is left in the temp folder", left() == [])

need = (3 << 20) - 100
with room(ws.ZIP_MARGIN + need - 1):
    e = download(big).error
    ok("less free room than the folder and the margin: refused, naming the size", e is not None and "3 MB" in str(e) and "3 ميجا" in e.ar)
    ok("no room: nothing is left in the temp folder", left() == [])
with room(ws.ZIP_MARGIN + need):
    ok("just enough room: it downloads", download(big).names == ["big/a", "big/b"])

with room(64 << 20, total=64 << 20):
    ok("a small temp filesystem still packs a small folder", download(small).names == ["small/a", "small/b"])
    huge = folder("over-quarter", a=49 << 20)
    ok("a small temp filesystem keeps a quarter free", download(huge).error is not None and left() == [])

growing = folder("growing", log=1000)
real_fits = ws.zip_fits


def grows(total):
    real_fits(total)
    with open(str(growing / "log"), "ab") as h:
        h.write(b"x" * 100000)


with room(1 << 39), patched(ws, "zip_fits", grows):
    packed = []
    me = types.SimpleNamespace(send_file=lambda path, *a: packed.append(zipfile.ZipFile(io.BytesIO(path.read_bytes())).read("growing/log")))
    ws.Handler.zip(me, {"path": str(growing)})
ok("a file that grows while packing: only the measured size goes in", packed == [b"\0" * 1000])

with room(1 << 40):
    made_one = []
    with patched(tempfile, "mkstemp", lambda **kw: made_one.append(kw)):
        d = download(small, check="1")
    ok("check only: an empty answer and no archive", d.body == (200, {}) and not made_one and d.names is None)

holds = folder("holds", a=10)
(holds / "temp").mkdir()
(holds / "temp" / "note").write_text("kept")
(holds / "temp" / (ws.ZIP_PREFIX + "other.zip")).write_bytes(b"0" * 5000)  # another download in the making
with room(1 << 40), patched(tempfile, "tempdir", str(holds / "temp")):
    d = download(holds)
ok("a folder that holds the temp folder: no archive goes into the archive", d.names == ["holds/a", "holds/temp/note"])
ok("a folder that holds the temp folder: the archive stays small", 0 < d.size < 1000)


def full_disk(*a, **kw):
    writes.append(1)
    raise OSError(errno.ENOSPC, "No space left on device")


writes = []
with room(1 << 40), patched(zipfile._ZipWriteFile, "write", full_disk):
    d = download(small)
ok("no space while writing: refused in both languages", d.error is not None and str(d.error) != d.error.ar)
ok("no space: the walk stops at the first error", len(writes) == 1)
ok("no space: nothing is left in the temp folder", left() == [])

writes = []
# the zip object that could not close complains once more when it is thrown away: not a finding
with room(1 << 40), patched(zipfile._ZipWriteFile, "close", full_disk), patched(sys, "unraisablehook", lambda u: None):
    d = download(small)
    gc.collect()
ok("no space when an entry is closed: refused, and nothing is left", d.error is not None and left() == [])

real_info = zipfile.ZipInfo.from_file


def locked_away(full, name):
    if full.endswith("a"):
        raise PermissionError(errno.EACCES, "Permission denied")
    return real_info(full, name)


with room(1 << 40), patched(zipfile.ZipInfo, "from_file", locked_away):
    ok("a file that cannot be read is left out", download(small).names == ["small/b"])

shutil.rmtree(str(tmp), ignore_errors=True)
print("\n%d failed" % len(failed) if failed else "\nall good")
sys.exit(1 if failed else 0)
