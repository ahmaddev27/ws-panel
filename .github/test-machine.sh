#!/bin/bash
# Makes a plain ubuntu:24.04 container into the machine that test/README.md asks for. Run as root from the checkout, with dist/ws.py built.
[ "$WS_THROWAWAY" = yes ] || { echo "Only for a machine that you can throw away."; exit 1; }
set -euxo pipefail

export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -yq tmux nginx apache2 caddy postgresql openssh-server openssh-client python3 python3-pexpect python3-pip \
  sudo procps psmisc ca-certificates xvfb xauth ripgrep iproute2 cron git openssl curl file less
# the shared browser wants a real Chrome, not the snap package
curl -fsSLo /tmp/chrome.deb https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
apt-get install -yq /tmp/chrome.deb

python3 -m pip install --quiet --break-system-packages playwright==1.66.1
python3 -m playwright install --with-deps chromium

# Node for the test users too: the panel wants it for Claude's browser tool, and their PATH has no tool cache
cp -a "$(dirname "$(dirname "$(readlink -f "$(command -v node)")")")/." /usr/local/

# The panel's files, out of the packed file under test: src/ws.py, which most tests run, reads them from dist/.
python3 - <<'PY'
import compare
for name, data in compare.parts("dist/ws.py")[1].items():
    if name != "the Python part":
        open("dist/" + name, "wb").write(data)
PY

# the version that test/rig/claude was written against
npm install --prefix /home/claude/cc @anthropic-ai/claude-code@2.1.358
mkdir -p /home/claude/cc/proj /home/claude/ws
cp -a . /home/claude/ws/
chown -R root:root /home/claude
chmod -R a+rX /home/claude

id dev >/dev/null 2>&1 || useradd -m -s /bin/bash dev
id fresh >/dev/null 2>&1 || useradd -m -s /bin/bash fresh
install -d -o fresh -g fresh /home/fresh/bin /home/fresh/.local /home/fresh/.local/bin

mkdir -p /run/sshd
ssh-keygen -A
/usr/sbin/sshd -p 2222

# The rig's names, at this machine's address and at the one that live1.py calls its public one. No public DNS: the panel
# asks dns.google first, which knows nothing of these names, so that it asks this file instead.
ip addr add 192.0.2.2/32 dev lo
printf '%s livesite.test panel.livesite.test\n192.0.2.2 panel.livesite.test\n127.0.0.1 dns.google\n' "$(hostname -I | cut -d' ' -f1)" >> /etc/hosts

# the pictures that the screen tests upload: first.py expects 60 px of width
python3 - <<'PY'
import struct, zlib
def chunk(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 60, 60, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress((b"\0" + b"\x80\x40\x20" * 60) * 60)) + chunk(b"IEND", b"")
for path in ("/home/claude/cc/proj/shot.png", "/tmp/w1.png"):
    open(path, "wb").write(png)
PY

# the live site and database that the tests expect to find running
bash /home/claude/ws/test/rig/live.sh
