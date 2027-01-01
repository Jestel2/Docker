# Family calendar viewer (lunch LXC)

This is a deliberately narrow, read-only page for the home network.  It does
not authenticate visitors, but it does not expose Home Assistant to them
either.  The LXC holds the HA token and obtains exactly these calendar entities:

- `calendar.tv_amelia`
- `calendar.tv_peyton_and_evelynn`
- `calendar.tv_birthdays`
- `calendar.tv_middlebury_days_off`
- `calendar.tv_lunch`

No client can select another entity.  The response emits only an event title,
start/end and all-day flag.  Descriptions, locations, URLs, attendees,
source-calendar names and all other API fields are discarded.  An incomplete
or unknown event is hidden.

## LXC deployment

Use a minimal, unprivileged Debian/Ubuntu LXC on VLAN60 with DHCP initially.
Do not add a public DNS record, reverse-proxy host, NAT rule, or HA
`trusted_networks` entry.  The application performs an IP allowlist check in
addition to the network firewall; set `ALLOWED_NETWORKS` to the specific home
ranges that should access it.

Copy this directory to the container, then as root:

```sh
cd /opt/family-calendar-viewer-source
./install.sh
editor /etc/family-calendar-viewer/env
systemctl start family-calendar.service
systemctl status family-calendar.service
```

Create a dedicated HA long-lived token with no more access than Home Assistant
permits for the required safe calendar and weather reads.  Type it directly in
the container; never put it in Git, chat, a shell history, or this repository.
Confirm the exact Met.no entity ID in HA Developer Tools and set
`WEATHER_ENTITY` accordingly.

The service listens on port 8088.  Restrict it to intended home CIDRs at the
host firewall too.  Example verification, from an allowed LAN host:

```sh
curl -fsS http://LXC-IP:8088/api/calendar
```

Its JSON must contain only `generated_at`, `today`, `events`, `weather` and
each event’s `title`, `start`, `end`, `all_day`.  Test from an outside address
after confirming there is no NAT or proxy route; it must fail.  Inspect that no
event from a source calendar appears before treating the service as complete.

## Local checks

```sh
python3 -m unittest discover -s tests -v
python3 -m py_compile src/family_calendar.py
```
