#!/bin/sh
# Root-only installer for a fresh Debian/Ubuntu LXC.  The operator supplies the
# token interactively in /etc/family-calendar-viewer/env; this script never
# creates, reads, or logs it.
set -eu

install -d -m 0755 /opt/family-calendar-viewer /etc/family-calendar-viewer /var/lib/family-calendar-viewer
install -m 0644 src/family_calendar.py /opt/family-calendar-viewer/family_calendar.py
install -m 0644 systemd/family-calendar.service /etc/systemd/system/family-calendar.service

if ! getent group family-calendar >/dev/null; then
    groupadd --system family-calendar
fi
if ! getent passwd family-calendar >/dev/null; then
    useradd --system --home-dir /var/lib/family-calendar-viewer --shell /usr/sbin/nologin --gid family-calendar family-calendar
fi
chown family-calendar:family-calendar /var/lib/family-calendar-viewer

if [ ! -f /etc/family-calendar-viewer/env ]; then
    install -m 0640 -o root -g family-calendar systemd/family-calendar.env.example /etc/family-calendar-viewer/env
    echo "Created /etc/family-calendar-viewer/env. Add the HA token and correct weather entity before starting the service."
fi

systemctl daemon-reload
systemctl enable family-calendar.service
echo "When the env file is complete: systemctl start family-calendar.service"
