# The panel's address on servers that already serve sites, laid out in the many ways people do it.
import sys; sys.path.insert(0, "/home/claude/ws/test/rig"); import guard
# What every visitor of the live site gets must be the same before, during and after, whatever name or address they used.
import hashlib, os, re, shutil, socket, ssl, subprocess, sys, threading, time
CA, KEY = "/etc/ssl/live/livesite.test.pem", "/etc/ssl/live/livesite.test.key"
sh = lambda c: subprocess.run(["bash", "-c", c], capture_output=True, text=True)
IP = sh("hostname -I").stdout.split()[0]
SSLN = "ssl_certificate %s; ssl_certificate_key %s;" % (CA, KEY); SSLA = "SSLEngine on\nSSLCertificateFile %s\nSSLCertificateKeyFile %s\n" % (CA, KEY)
def ask(ip, port, host, sni=None, tls=False):
    try:
        s = socket.create_connection((ip, port), 3); cert = ""
        if tls:
            x = ssl._create_unverified_context(); s = x.wrap_socket(s, server_hostname=sni); cert = hashlib.sha256(s.getpeercert(True)).hexdigest()[:8]
        s.sendall(("GET / HTTP/1.1\r\nHost: %s\r\nConnection: close\r\n\r\n" % host).encode()); b = b""
        while True:
            c = s.recv(4096)
            if not c: break
            b += c
        h, _, body = b.partition(b"\r\n\r\n"); loc = re.search(rb"(?i)^location: (.*?)\r?$", h, re.M); return (h.split(b" ")[1].decode(), loc.group(1).decode() if loc else "", hashlib.sha256(body).hexdigest()[:8], cert)
    except OSError as e: return ("no answer", type(e).__name__)
def visits():
    r = {}
    for ip in ("127.0.0.1", IP, "::1"):
        for host in ("livesite.test", "customer-domain.example", ip if ":" not in ip else "[::1]"):
            r[ip, 80, host] = ask(ip, 80, host); r[ip, 443, host] = ask(ip, 443, host, host if host[0].isalpha() else None, True)
    return r
def sums():
    r = {}
    for top in ("/etc/nginx", "/etc/apache2", "/etc/caddy", "/var/www"):
        for d, ds, fs in os.walk(top):
            for f in fs + ds:
                p = os.path.join(d, f); r[p] = os.readlink(p) if os.path.islink(p) else hashlib.sha256(open(p, "rb").read()).hexdigest() if os.path.isfile(p) else "dir"
    return r
def stop():
    sh("nginx -s stop; apache2ctl stop; pkill -x caddy"); time.sleep(1.2)
def nginx(sites, conf=None, main=None):
    stop(); sh("rm -rf /etc/nginx/sites-enabled/* /etc/nginx/conf.d/*; cp /home/claude/ws/test/rig/conf/nginx.conf /etc/nginx/nginx.conf")
    if main: open("/etc/nginx/nginx.conf", "w").write(main)
    for n, t in sites.items(): open("/etc/nginx/" + n, "w").write(t)
    r = sh("nginx -t && nginx"); assert r.returncode == 0, r.stderr; time.sleep(.6)
def apache(sites, main="", tls=True):
    stop(); sh("rm -rf /etc/apache2/sites-enabled/* /etc/apache2/sites-available/*; cp /home/claude/ws/test/rig/conf/apache2.conf /etc/apache2/apache2.conf; a2dismod -q -f proxy_wstunnel proxy_http proxy headers rewrite; %s -q -f ssl" % ("a2enmod" if tls else "a2dismod"))
    open("/etc/apache2/apache2.conf", "a").write(main)
    for n, t in sites.items(): open("/etc/apache2/sites-available/" + n, "w").write(t); sh("a2ensite -q " + n)
    r = sh("apache2ctl configtest && apache2ctl start"); assert r.returncode == 0, r.stderr; time.sleep(1)
def one(title, want):
    """want: "in" when the panel must get its address, "out" when it has to say no and change nothing."""
    sh("rm -rf /etc/letsencrypt/live /var/www/ws-acme"); a, was = visits(), sums(); bad, end = [], threading.Event()
    def watch():
        while not end.is_set():
            v = ask(IP, 80, "customer-domain.example"); w = ask(IP, 443, "customer-domain.example", "customer-domain.example", True)
            if v != a[IP, 80, "customer-domain.example"]: bad.append((80, v))
            if w != a[IP, 443, "customer-domain.example"] and not (w[0] in ("no answer", "403") and a[IP, 443, "customer-domain.example"][0] == "no answer"): bad.append((443, w))
            time.sleep(.02)
    th = threading.Thread(target=watch); th.start()
    E = "env WS_IP=%s SSL_CERT_FILE=/tmp/test-ca.crt python3 /home/fresh/.local/bin/ws domain " % IP
    r = sh("/home/claude/ws/test/rig/fresh.sh %s panel.livesite.test </dev/null" % E); b, now = visits(), sums(); up = "passkey" in sh("curl -sk -m 5 --noproxy '*' --resolve panel.livesite.test:443:%s https://panel.livesite.test/api/hello" % IP).stdout
    off = sh("/home/claude/ws/test/rig/fresh.sh %s off" % E); end.set(); th.join(); time.sleep(1.5); c, last = visits(), sums()
    shut = lambda v: isinstance(v, tuple) and (v[0] in ("no answer", "403")); diff = lambda x, y: sorted(k for k in set(x) | set(y) if x.get(k) != y.get(k) and not (shut(x.get(k)) and shut(y.get(k)))); skip = lambda l: [k for k in l if "mods-enabled" not in str(k)]
    res = {"panel is up": up == (want == "in"), "visitors see the same": not diff(a, b), "at every moment": not bad, "the same afterwards": not diff(a, c), "no file left behind": not skip(diff(was, last)), "none of theirs changed": not [k for k in diff(was, now) if k in was]}
    print(("PASS " if all(res.values()) else "FAIL ") + title)
    if not all(res.values()): print("   ", [k for k, v in res.items() if not v]); print("   ", [(k, a[k], b[k]) for k in diff(a, b)][:3], bad[:2], diff(was, last)[:4]); print("    " + "\n    ".join((r.stdout + r.stderr).strip().splitlines()[-5:]))
    elif want == "out": print("    says: " + (r.stdout + r.stderr).strip().splitlines()[-1][:300])
    return all(res.values())
def plain(names, listen80="listen 80;", listen443="listen 443 ssl;", more=""):
    return "server { %s server_name %s; return 301 https://$host$request_uri; }\nserver { %s server_name %s; %s root /var/www/live; %s }\n" % (listen80, names, listen443, names, SSLN, more)
def vh(names, a80="*:80", a443="*:443"):
    return "<VirtualHost %s>\nServerName %s\nDocumentRoot /var/www/live\n</VirtualHost>\n<VirtualHost %s>\nServerName %s\nDocumentRoot /var/www/live\n%s</VirtualHost>\n" % (a80, names, a443, names, SSLA)
if __name__ == "__main__":
    if not os.path.exists("/home/claude/ws/test/rig/conf/nginx.conf"): sh("cp /etc/nginx/nginx.conf /home/claude/ws/test/rig/conf/nginx.conf; cp /etc/apache2/apache2.conf /home/claude/ws/test/rig/conf/apache2.conf")
    std = open("/home/claude/ws/test/rig/conf/nginx.conf").read(); res = []; only = sys.argv[1:]
    def run(title, want, make):
        if not only or any(o in title for o in only): make(); res.append(one(title, want))
    run("nginx: marked as the default", "in", lambda: nginx({"sites-enabled/live": plain("livesite.test", "listen 80 default_server;", "listen 443 ssl default_server;")}))
    run("nginx: the only site, not marked, answers for every name", "in", lambda: nginx({"sites-enabled/live": plain("livesite.test")}))
    if socket.has_ipv6 and os.path.exists("/proc/net/if_inet6"): run("nginx: also on IPv6", "in", lambda: nginx({"sites-enabled/live": plain("livesite.test", "listen 80; listen [::]:80;", "listen 443 ssl; listen [::]:443 ssl;")}))
    run("nginx: the site is in conf.d", "in", lambda: nginx({"conf.d/default.conf": plain("livesite.test")}))
    run("nginx: a site late in the alphabet", "in", lambda: nginx({"sites-enabled/www.livesite.test.conf": plain("livesite.test"), "conf.d/yy.conf": plain("other.test")}))
    run("nginx: on one address only", "in", lambda: nginx({"sites-enabled/live": plain("livesite.test", "listen %s:80;" % IP, "listen %s:443 ssl;" % IP) + plain("inside.test", "listen 127.0.0.1:80;", "listen 127.0.0.1:443 ssl;")}))
    run("nginx: http only", "in", lambda: nginx({"sites-enabled/live": "server { listen 80; server_name livesite.test; root /var/www/live; }"}))
    run("nginx: the site is written in nginx.conf itself, after the folders", "out", lambda: nginx({}, main=std.replace("include /etc/nginx/sites-enabled/*;", "include /etc/nginx/sites-enabled/*;\n" + plain("livesite.test"))))
    run("nginx: a wildcard site", "in", lambda: nginx({"sites-enabled/live": plain("*.livesite.test livesite.test")}))
    run("apache: usual", "in", lambda: apache({"live.conf": vh("livesite.test")}))
    run("apache: a site late in the alphabet", "in", lambda: apache({"www.livesite.test.conf": vh("livesite.test")}))
    run("apache: on one address only", "in", lambda: apache({"live.conf": vh("livesite.test", IP + ":80", IP + ":443") + vh("inside.test", "127.0.0.1:80", "127.0.0.1:443")}))
    run("apache: no virtual hosts at all", "out", lambda: apache({}, "DocumentRoot /var/www/live\n"))
    run("apache: http only", "in", lambda: apache({"live.conf": "<VirtualHost *:80>\nServerName livesite.test\nDocumentRoot /var/www/live\n</VirtualHost>\n"}))
    run("apache: https never switched on", "in", lambda: apache({"live.conf": "<VirtualHost *:80>\nServerName livesite.test\nDocumentRoot /var/www/live\n</VirtualHost>\n"}, tls=False))
    print("%d of %d" % (sum(res), len(res))); stop()
