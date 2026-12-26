# The demo page: the same panel with demo.js in front of it.
import os, re, shutil
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))) + "/"
D, O = R + "dist/", R + "demo-site/"
shutil.rmtree(O, ignore_errors=True); os.makedirs(O)
h = open(D + "index.html").read()
h = h.replace("<title>Workspace</title>", '<title>Workspace demo</title>\n<meta name="claude:search" content="Demo of a self-hosted developer workspace for Claude Code on a VPS, in English and Arabic, light and dark: an overview with alerts, statistics and charts for all projects, and for each project its own Claude chat, code editor, files, terminal, shared Chrome browser, Git, CI, tasks, memory and servers. All data is made up.">')
h = re.sub(r'<link rel="manifest".*?>\n|<meta name="apple-.*?>\n|<link rel="apple-touch-icon".*?>\n', "", h)
h = h.replace('<script src="app.js"></script>', '<script src="demo.js"></script>\n<script src="app.js"></script>')
h = h.replace('<meta name="n" content="%NONCE%">\n', "")
open(O + "index.html", "w").write(h); shutil.copy(R + "src/demo/demo.js", O + "demo.js")
for f in ("app.js", "code.js", "app.css", "icon-180.png", "la.woff2", "ar4.woff2", "ar5.woff2", "ar6.woff2"): shutil.copy(D + f, O + f)
print(sum(os.path.getsize(O + f) for f in os.listdir(O)) // 1024, "KB", sorted(os.listdir(O)))
