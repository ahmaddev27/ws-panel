# Fold dist/ into one file: dist/ws.py is everything the server needs.
import base64, gzip, os
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dist", "")
S = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src", "ws.py")
names = ["index.html", "app.js", "code.js", "app.css", "manifest.webmanifest", "icon-180.png", "icon-512.png", "la.woff2", "ar4.woff2", "ar5.woff2", "ar6.woff2"]
def data(n):
    b = open(D + n, "rb").read()
    return gzip.compress(b, 9, mtime=0) if n.endswith((".html", ".js", ".css", ".webmanifest")) else b
body = "# The web panel, built from src/ui (Preact, CodeMirror and Phosphor Icons, MIT; Geist and IBM Plex Sans Arabic, SIL OFL 1.1).\nASSETS.update({\n" + "".join(
    '    "%s": "%s",\n' % (n, base64.b64encode(data(n)).decode()) for n in names) + "})\n"
s = open(S, encoding="utf-8").read(); assert s.count("# @@ASSETS@@\n") == 1
out = D + "ws.py"; open(out, "w", encoding="utf-8", newline="\n").write(s.replace("# @@ASSETS@@\n", body)); os.chmod(out, 0o755)
print("dist/ws.py %d KB" % (os.path.getsize(out) // 1024))
