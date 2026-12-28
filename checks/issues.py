#!/usr/bin/env python3
"""Tasks and GitHub issues: the list, its grouping and each action, with a stand-in for `gh`.

Safe anywhere: `gh` answers from fixtures and only writes down what it was asked, `git` is a stand-in that knows each
project's origin, and everything is in a temp folder. GitHub is never reached. Run it as `python3 checks/issues.py`. It
needs a POSIX system.
"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

# the slim Python images have no git
GIT = """#!%s
import os, sys
a = sys.argv[1:]
if "config" not in a:
    print("# branch.head main")
    sys.exit()
origin = os.path.join(a[1], "origin")
if not os.path.exists(origin):
    sys.exit(1)
with open(origin) as f:
    print(f.read())
""" % sys.executable

STAND_IN = """#!%s
import json, os, sys
a = sys.argv[1:]
mode = os.environ.get("FAKE_MODE", "")
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps(a) + "\\n")
if mode == "fail":
    sys.exit("gh: the stand-in refuses (HTTP 422)")
if mode == "anonymous":
    sys.exit("To get started with GitHub CLI, please run:  gh auth login")
if "-X" in a:
    print(json.dumps({"number": 42, "html_url": "https://github.com/demo/shop/issues/42"}))
else:
    with open(os.path.join(os.environ["FAKE_DIR"], "milestones" if "/milestones?" in a[1] else "issues")) as f:
        print(f.read())
""" % sys.executable


def milestone(n, title, due, opened=1, closed=0):
    return {"number": n, "title": title, "due_on": due, "open_issues": opened, "closed_issues": closed,
            "html_url": "https://github.com/demo/shop/milestone/%d" % n}


def issue(n, title, milestone_n=0, labels=(), **more):
    return dict({"number": n, "title": title, "html_url": "https://github.com/demo/shop/issues/%d" % n,
                 "labels": [{"name": x} for x in labels], "milestone": {"number": milestone_n} if milestone_n else None}, **more)


MILESTONES = [milestone(1, "Someday", None), milestone(2, "Second", "2030-03-01T08:00:00Z"),
              milestone(3, "First", "2030-01-01T08:00:00Z", 2, 3)]
ISSUES = [issue(7, "Pay on delivery", 3, ("bug", "urgent")), issue(8, "A pull request", 3, pull_request={}),
          issue(9, "No milestone"), issue(10, "Its milestone is closed", 99)]

tmp = Path(tempfile.mkdtemp(prefix="ws-check-"))
for d in ("bin", "empty", "projects/shop/.git", "projects/local/.git"):
    (tmp / d).mkdir(parents=True)
(tmp / "issues").write_text(json.dumps(ISSUES))
(tmp / "milestones").write_text(json.dumps(MILESTONES))
(tmp / "projects" / "shop" / "origin").write_text("https://github.com/demo/shop.git")
for tool, script in (("gh", STAND_IN), ("git", GIT)):
    (tmp / "bin" / tool).write_text(script)
    (tmp / "bin" / tool).chmod(0o755)
fake = tmp / "bin" / "gh"
log = tmp / "log"
os.environ.update(PATH="%s%s%s" % (tmp / "bin", os.pathsep, os.environ["PATH"]), HOME=str(tmp), WS_HOME=str(tmp / "home"),
                  WS_ROOT=str(tmp / "projects"), FAKE_DIR=str(tmp), FAKE_LOG=str(log))
if shutil.which("gh") != str(fake):
    sys.exit("the stand-in is not the gh that would run: stopping")

spec = importlib.util.spec_from_file_location("ws", str(Path(__file__).resolve().parent.parent / "src" / "ws.py"))
ws = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ws)

failed = []


def ok(name, cond):
    print("%s %s" % ("ok " if cond else "!! ", name))
    if not cond:
        failed.append(name)


def mode(m=""):
    ws.GIT_ENV["FAKE_MODE"] = m


def calls():
    """What gh was asked since the last look."""
    got = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    log.write_text("")
    return got


def refuses(fn, *args):
    try:
        fn(*args)
    except ws.Err as e:
        return str(e) != e.ar
    return False


def do(op, project="shop", **more):
    return ws.api_do(dict(more, op=op, p=project))


def read(project="shop"):
    return ws.api_get("/api/issues", {"p": project})


def note(text):
    do("task.add", t=text)
    return ws.cfg("shop")["tasks"][0]["id"]


def notes():
    return [t["id"] for t in ws.cfg("shop")["tasks"]]


# the list
d = read()
ok("list: the repository comes from origin", d["repo"] == "demo/shop" and d["connected"] and not d["error"])
ok("list: milestones by due date, the one without last", [m["title"] for m in d["milestones"]] == ["First", "Second", "Someday"])
ok("list: counts of a milestone", (d["milestones"][0]["open"], d["milestones"][0]["closed"]) == (2, 3))
ok("list: pull requests are dropped", [i["n"] for i in d["issues"]] == [7, 9, 10])
ok("list: each issue has its group", [i["milestone"] for i in d["issues"]] == [3, 0, 0])
ok("list: labels are names", d["issues"][0]["labels"] == ["bug", "urgent"])
ok("list: two requests", len(calls()) == 2)
read()
ok("list: kept for the next look", not calls())

ok("no repo: an empty answer", read("local") == {"repo": ""})
ok("no repo: gh is not asked", not calls())
ok("no repo: an action is refused", refuses(do, "issue.close", "local"))
ok("no such project: refused", refuses(read, "nothing"))
ok("no repo, no project: gh is not asked", not calls())

# new, close, reopen
r = do("issue.new", title="  Add   coupons ", body="Line one\n@not-a-file", milestone=3)
sent = calls()[-1]
ok("new: returns the number and the link", r == {"n": 42, "url": "https://github.com/demo/shop/issues/42"})
ok("new: POST to the project's repository", sent[:4] == ["api", "repos/demo/shop/issues", "-X", "POST"])
ok("new: title, body and milestone", sent[4:] == ["-f", "title=Add coupons", "-f", "body=Line one\n@not-a-file", "-F", "milestone=3"])
read()
ok("new: the next look asks GitHub again", len(calls()) == 2)
do("issue.new", title="x" * 300, body="y" * 30000, repo="someone/else")
sent = calls()[-1]
ok("new: long texts are cut", len(sent[5]) == len("title=") + 200 and len(sent[7]) == len("body=") + 20000)
ok("new: no milestone unless picked, and the page cannot name a repository", len(sent) == 8 and sent[1] == "repos/demo/shop/issues")
ok("new: an empty title is refused", refuses(do, "issue.new") and not calls())
for bad in (0, -1, "1.5", "7/../x", "7\n", None, True):
    ok("bad number %r: refused before gh" % (bad,), refuses(lambda: do("issue.close", n=bad)) and not calls())
ok("bad milestone: refused before gh", refuses(lambda: do("issue.new", title="t", milestone="@/etc/hostname")) and not calls())
for op, state in (("issue.close", "closed"), ("issue.reopen", "open")):
    do(op, n=7)
    ok("%s: PATCH state=%s" % (op, state), calls() == [["api", "repos/demo/shop/issues/7", "-X", "PATCH", "-f", "state=" + state]])

# a note becomes an issue
a, b = note("Smaller photos"), note("z" * 400)
do("task.issue", id=a, milestone=2)
sent = calls()[-1]
ok("note: its text is the title, under the milestone", "title=Smaller photos" in sent and "milestone=2" in sent)
ok("note: removed once the issue exists", notes() == [b])
do("task.issue", id=b)
ok("long note: nothing of its text is lost", "body=" + "z" * 400 in calls()[-1] and not notes())
moved, real = note("First wording"), ws.issue_new


def meanwhile(*a):
    ws.task_op("shop", "set", {"id": moved, "t": "Second wording"})
    return real(*a)


ws.issue_new = meanwhile
do("task.issue", id=moved)
ws.issue_new = real
ok("changed meanwhile: the note stays with its new words", notes() == [moved] and "title=First wording" in calls()[-1])
ws.task_op("shop", "rm", {"id": moved})
kept = note("Stays here")
mode("fail")
ok("refused: the error is shown", refuses(lambda: do("task.issue", id=kept)))
ok("refused: the note stays", notes() == [kept])
ok("refused: closing shows the error too", refuses(lambda: do("issue.close", n=7)))
calls()

# GitHub says no
d = read()
ok("read refused: the error is in the answer", d["connected"] and "refuses" in d["error"] and d["issues"] == [])
mode("anonymous")
d = ws.issues("shop")
ok("not signed in: says it is not connected", not d["connected"] and d["error"] == str(ws.NO_GH))
mode()

ws.git_info("shop", ttl=0)
path, ws.GIT_ENV["PATH"] = ws.GIT_ENV["PATH"], str(tmp / "empty")
d = ws.issues("shop")
ok("no gh: a clean answer", not d["connected"] and d["error"] == str(ws.NO_GH_TOOL))
ok("no gh: an action is refused in both languages", refuses(lambda: do("issue.close", n=7)))
ws.GIT_ENV["PATH"] = path

shutil.rmtree(str(tmp), ignore_errors=True)
print("\n%d failed" % len(failed) if failed else "\nall good")
sys.exit(1 if failed else 0)
