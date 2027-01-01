#!/bin/sh
set -eu
cd "$(dirname "$0")"
id sofahelm >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin sofahelm
install -d /opt/sofahelm
install -m 644 hub.py photos.py phone.html /opt/sofahelm/
install -m 644 sofahelm-hub.service /etc/systemd/system/
if ! test -s /etc/sofahelm.key; then
    umask 077
    python3 -c 'import secrets; print(secrets.token_urlsafe(48))' > /etc/sofahelm.key
fi
chown root:sofahelm /etc/sofahelm.key
chmod 640 /etc/sofahelm.key
systemctl daemon-reload
systemctl enable sofahelm-hub
systemctl restart sofahelm-hub
