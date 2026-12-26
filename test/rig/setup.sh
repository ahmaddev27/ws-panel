#!/bin/bash
[ "$WS_THROWAWAY" = yes ] || { echo "Only for a machine that you can throw away: these tests rebuild users, web server settings and a database. If this is one: export WS_THROWAWAY=yes"; exit 1; }
# (re)build the test user's home
set -e
runuser -u dev -- env TMUX_TMPDIR=/home/dev/sock tmux kill-server 2>/dev/null || true
rm -rf /home/dev/{Downloads,bin,projects,.ws,.claude,.claude.json,.ssh,gh-remote,sock,apps,.gitconfig} /tmp/gh-out /tmp/gh-public /tmp/gh-badsum /tmp/claude-args.log /tmp/gh-args.log
mkdir -p /home/dev/bin /home/dev/sock /home/dev/gh-remote /home/dev/.ssh /home/dev/apps/old-site /home/dev/.claude
cp /home/claude/ws/test/rig/{claude,gh} /home/dev/bin/
echo '<h1>old</h1>' > /home/dev/apps/old-site/index.html
echo '{"loggedIn": true, "authMethod": "claude.ai", "email": "me@example.com", "subscriptionType": "max", "loginExpiresAt": "2027-01-20T10:00:00Z"}' > /home/dev/.claude/.fake-login
cat >> /home/dev/.gitconfig <<'G'
[user]
	name = Dev
	email = dev@example.com
[init]
	defaultBranch = main
[commit]
	gpgsign = false
G
chown -R dev:dev /home/dev
/home/claude/ws/test/rig/as-dev.sh bash -lc '
cd /tmp && rm -rf seed && for r in shop-api clinic.site; do git init -q --bare ~/gh-remote/$r.git; git init -q seed; cd seed; echo "# $r" > README.md; mkdir -p src; printf "exports.total = (a, b) => a + b;\n" > src/total.js; echo "Read the docs first." > AGENTS.md; git add -A; git commit -qm "first commit"; git push -q ~/gh-remote/$r.git HEAD:main; git -C ~/gh-remote/$r.git symbolic-ref HEAD refs/heads/main; cd ..; rm -rf seed; done'
echo ready
