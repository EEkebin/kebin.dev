#!/bin/bash
# Deploy the homepage and nginx config from this repo checkout onto the web VM.
# Usage (as root on the web VM):  /srv/kebin.dev/infra/web/deploy.sh [--no-pull]
set -euo pipefail
REPO=/srv/kebin.dev
WEBROOT=/var/www/kebin.dev

cd "$REPO"
[ "${1:-}" = "--no-pull" ] || git pull --ff-only

# site
mkdir -p "$WEBROOT"
rsync -a --delete "$REPO/site/" "$WEBROOT/"
# pre-compress text assets for gzip_static (level 9, keep originals)
find "$WEBROOT" -type f \( -name "*.html" -o -name "*.css" -o -name "*.js" -o -name "*.svg" -o -name "*.txt" -o -name "*.sh" -o -name "*.ps1" -o -name "*.json" \) -exec gzip -9 -k -f {} \;
chown -R nginx:nginx "$WEBROOT"

# nginx: snippets + every server block in the repo
install -m 644 "$REPO"/infra/web/nginx/snippets/*.conf /etc/nginx/snippets/
install -m 644 "$REPO"/infra/web/nginx/conf.d/*.conf   /etc/nginx/conf.d/
# sites parked in nginx/disabled/ are turned off: make sure no live copy is left behind
for f in "$REPO"/infra/web/nginx/disabled/*.conf; do [ -e "$f" ] && rm -f "/etc/nginx/conf.d/$(basename "$f")"; done
nginx -t
systemctl reload nginx

# status endpoint
install -m 644 "$REPO/infra/web/status/kebin-status.service" /etc/systemd/system/kebin-status.service
systemctl daemon-reload
systemctl enable --now kebin-status.service >/dev/null
systemctl restart kebin-status.service

# share.kebin.dev service
# share.kebin.dev is turned off (README "Turned-off services"): keep it stopped and disabled.
# To turn it back on, restore the four lines from git history (install, daemon-reload, enable --now, restart).
systemctl disable --now kebin-share.service >/dev/null 2>&1 || true

echo "deployed $(git rev-parse --short HEAD)"
