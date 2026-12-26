#!/bin/bash
[ "$WS_THROWAWAY" = yes ] || { echo "Only for a machine that you can throw away: these tests rebuild users, web server settings and a database. If this is one: export WS_THROWAWAY=yes"; exit 1; }
# a server with live work on it: nginx with an https site and a PostgreSQL database
set -e
mkdir -p /etc/ssl/live /var/www/live; cd /etc/ssl/live
[ -f ca.pem ] || { openssl req -x509 -newkey rsa:2048 -nodes -keyout ca.key -out ca.pem -days 3650 -subj "/CN=Test CA" -addext "keyUsage=critical,keyCertSign,cRLSign" -addext "basicConstraints=critical,CA:TRUE" 2>/dev/null; }
mk() { openssl req -newkey rsa:2048 -nodes -keyout $1.key -out $1.csr -subj "/CN=$1" 2>/dev/null; printf "subjectAltName=DNS:$1" > $1.ext; openssl x509 -req -in $1.csr -CA ca.pem -CAkey ca.key -CAcreateserial -out $1.pem -days 365 -extfile $1.ext 2>/dev/null; }
[ -f livesite.test.pem ] || mk livesite.test
echo '<h1>The live site</h1>' > /var/www/live/index.html
rm -f /etc/nginx/sites-enabled/default /etc/nginx/conf.d/ws-panel.conf
cat > /etc/nginx/sites-available/live <<'N'
server { listen 80; server_name livesite.test; return 301 https://$host$request_uri; }
server {
    listen 443 ssl http2;
    server_name livesite.test;
    ssl_certificate /etc/ssl/live/livesite.test.pem; ssl_certificate_key /etc/ssl/live/livesite.test.key;
    root /var/www/live;
}
N
ln -sfn /etc/nginx/sites-available/live /etc/nginx/sites-enabled/live
grep -q livesite.test /etc/hosts || echo "127.0.0.1 livesite.test panel.livesite.test" >> /etc/hosts
nginx -s stop 2>/dev/null || true; sleep 0.5; nginx
pg_ctlcluster 16 main start 2>/dev/null || true; sleep 1; runuser -u postgres -- psql -qc "drop database if exists shop" -c "create database shop" ; runuser -u postgres -- psql -q shop -c "create table orders(id int); insert into orders select generate_series(1,500)"
# stand-in for Let's Encrypt: checks the challenge folder over http like the real one, then writes a certificate
cat > /usr/local/bin/certbot <<'C'
#!/bin/bash
echo "certbot $*" >> /tmp/certbot.log
if [ "$1" = delete ]; then while [ $# -gt 0 ]; do [ "$1" = --cert-name ] && D=$2; shift; done; [ -n "$D" ] && rm -rf /etc/letsencrypt/{live,archive}/$D /etc/letsencrypt/renewal/$D.conf; exit 0; fi
while [ $# -gt 0 ]; do case "$1" in -w) W=$2; shift;; -d) D=$2; shift;; esac; shift; done
T=$(openssl rand -hex 8); mkdir -p "$W/.well-known/acme-challenge"; echo "$T" > "$W/.well-known/acme-challenge/$T"
IP=$(getent ahostsv4 $D | head -1 | cut -d' ' -f1)
G=$(curl -s --noproxy '*' "http://$D/.well-known/acme-challenge/$T"); rm -f "$W/.well-known/acme-challenge/$T"
[ "$G" = "$T" ] || { echo "challenge failed: got '$G'"; exit 1; }
cd /etc/ssl/live; openssl req -newkey rsa:2048 -nodes -keyout $D.key -out $D.csr -subj "/CN=$D" 2>/dev/null; printf "subjectAltName=DNS:$D" > $D.ext; openssl x509 -req -in $D.csr -CA ca.pem -CAkey ca.key -CAcreateserial -out $D.pem -days 90 -extfile $D.ext 2>/dev/null
mkdir -p /etc/letsencrypt/live/$D /etc/letsencrypt/renewal; cat $D.pem ca.pem > /etc/letsencrypt/live/$D/fullchain.pem; cp $D.key /etc/letsencrypt/live/$D/privkey.pem; echo "webroot_path = $W," > /etc/letsencrypt/renewal/$D.conf; echo "Successfully received certificate."
C
chmod +x /usr/local/bin/certbot; rm -rf /etc/letsencrypt/live/panel.livesite.test
cat /etc/ssl/certs/ca-certificates.crt /etc/ssl/live/ca.pem > /tmp/test-ca.crt; chmod 644 /tmp/test-ca.crt
echo "fresh ALL=(ALL) NOPASSWD: ALL" > /etc/sudoers.d/ws-test; chmod 440 /etc/sudoers.d/ws-test
curl -s --noproxy '*' --cacert /etc/ssl/live/ca.pem https://livesite.test/; runuser -u postgres -- psql -Atc "select count(*) from orders" shop
