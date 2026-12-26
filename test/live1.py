import sys; sys.path.insert(0, "/home/claude/ws/test/rig"); import guard
import pexpect, subprocess, threading, time, hashlib, os, json, ssl, socket, sys
def sums():
    r = {}
    for top in ("/etc/nginx", "/var/www/live", "/etc/postgresql"):
        for d, _, fs in os.walk(top):
            for f in fs:
                p = os.path.join(d, f)
                if os.path.isfile(p): r[p] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return r
pid = lambda pat: subprocess.run("pgrep -of '%s'" % pat, shell=True, capture_output=True, text=True).stdout.strip()
subprocess.run(["bash", "/home/claude/ws/test/rig/fresh-reset.sh", "/usr/bin/tmux"]); before, ng, pg = sums(), pid("nginx: master"), pid("postgres -D"); stop = threading.Event(); bad = set(); log = {"site": [0, 0], "db": [0, 0]}
def site():
    ctx = ssl.create_default_context(cafile="/etc/ssl/live/ca.pem")
    while not stop.is_set():
        try:
            with ctx.wrap_socket(socket.create_connection(("127.0.0.1", 443), 3), server_hostname="livesite.test") as s:
                s.sendall(b"GET / HTTP/1.1\r\nHost: livesite.test\r\nConnection: close\r\n\r\n"); ok = b"The live site" in b"".join(iter(lambda: s.recv(4096), b""))
        except OSError as e: ok = False; bad.add(str(e)[:120])
        log["site"][not ok] += 1; time.sleep(.03)
def db():
    p = subprocess.Popen(["runuser", "-u", "postgres", "--", "psql", "-At", "shop"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
    while not stop.is_set():
        try: p.stdin.write("select count(*) from orders;\n"); p.stdin.flush(); ok = p.stdout.readline().strip() == "500"
        except OSError: ok = False
        log["db"][not ok] += 1; time.sleep(.05)
[threading.Thread(target=f, daemon=True).start() for f in (site, db)]
c = pexpect.spawn("/home/claude/ws/test/rig/fresh.sh", ["env", "WS_IP=192.0.2.2", "SSL_CERT_FILE=/tmp/test-ca.crt", "python3", "/home/fresh/.local/bin/ws", "setup"], timeout=120, encoding="utf-8", dimensions=(50, 140)); c.logfile_read = open("/tmp/dom1.log", "w")
while True:
    i = c.expect([r"Choose a password.*: ", r"Again: ", r"apt now\? \[Y/n\] ", r"installer now\? \[Y/n\] ", r"every 5 minutes\? \[Y/n\] ", r"Address: ", r"Try again\? \[Y/n\] ", pexpect.EOF, pexpect.TIMEOUT])
    if i in (0, 1): c.sendline("fresh-pass-1")
    elif i in (2, 3): c.sendline("n")
    elif i == 4: c.sendline("n")
    elif i == 5: c.sendline("https://Panel.livesite.test/")
    elif i == 6: c.sendline("n")
    else: break
time.sleep(2); stop.set(); time.sleep(.3); after = sums(); print(open("/tmp/dom1.log").read()[-3800:])
new, gone, changed = sorted(set(after) - set(before)), sorted(set(before) - set(after)), [k for k in before if k in after and before[k] != after[k]]
print("site errors:", bad); print("new files:", new, "| gone:", gone, "| changed:", changed); print("nginx master", ng, "->", pid("nginx: master"), "| postgres", pg, "->", pid("postgres -D")); print("live site: %d good, %d failed | database: %d good, %d failed" % (*log["site"], *log["db"]))
