# Dispatcharr live TV integration

Operations repository: https://github.com/Jestel2/dispatcharr

Upstream 0.35.1 is pinned to the stable multi-architecture image digest in
the ARR Compose file. See https://github.com/Dispatcharr/Dispatcharr/pkgs/container/dispatcharr/versions.

## Verified deployment target (2026-12-31)

- Proxmox pve6, QEMU VM 128 (arr), 10.20.60.39.
- Active project: arr-stack.
- Working directory:
  /opt/docker-stacks/arr-stack/staging/packb-final-20261227-r4/arr-stack
- Active compose files, in order: compose.yaml, compose.override.yaml,
  ../compose.legacy-read-only.yaml.
- The live base file matched the earlier Git blob before adding Dispatcharr.
- TrueNAS share: /mnt/Jestertek (CIFS //truenas.tape.local/Jestertek).
  /mnt/Media itself is NOT a mount; its individual legacy subdirectories are
  separate mounts. Do not record to /mnt/Media/Recordings.
- App data: ./config/dispatcharr relative to active project directory.
- DVR data: /mnt/Jestertek/Recordings/Dispatcharr.
- Port 9191 binds loopback by default; set DISPATCHARR_BIND_IP=10.20.60.39
  in the active private .env for direct Plex LAN access after verifying IP.
  Keep private; no public port forward or tunnel. Restrict access to
  authorized networks via existing perimeter policies.
- Existing stack management scripts may hold stale host/path inventory.
  Reconcile separately; do not run a broad redeploy to install Dispatcharr.

## Deployment

Verify hostname, project labels, mounts, writable directories, free space,
available RAM, port 9191 and image digest. Create the local app data directory
owned by UID/GID 1000:1000 with mode 0750 before starting (the upstream image
defaults to UID/GID 1000); a root-owned 0750 directory caused a startup loop.
Do not recursively chown the NAS share. Then install only the reviewed
Dispatcharr base-file stanza, keeping all existing overrides, private env
files, and service configuration intact. Back up the live base with mode 600
before modifying it. Do not print resolved configuration or credentials.

From the verified working directory:
```bash
docker compose -p arr-stack -f compose.yaml -f compose.override.yaml -f ../compose.legacy-read-only.yaml --profile live-tv config --quiet
docker compose -p arr-stack -f compose.yaml -f compose.override.yaml -f ../compose.legacy-read-only.yaml --profile live-tv pull dispatcharr
docker compose -p arr-stack -f compose.yaml -f compose.override.yaml -f ../compose.legacy-read-only.yaml --profile live-tv up -d --no-deps dispatcharr
docker compose -p arr-stack -f compose.yaml -f compose.override.yaml -f ../compose.legacy-read-only.yaml --profile live-tv ps dispatcharr
```

Use the active existing secret handling, not placeholder credentials. Never
commit private .env, provider URLs, credentials, database files or recordings.
Verify HTTP and container stability, then initialize the admin from the LAN,
configure authorized sources/guide, and attach the app's HDHomeRun URL in Plex.
DNS can be added internally after verifying the address. Confirm an actual
recording is on the mounted TrueNAS share.

## Deployment evidence — 2026-12-31

- Deployed through pve6 guest agent to VM 128; pinned image pulled and only Dispatcharr started.
- Live base Git blob matched the reviewed merge `b42cb4e01d3460e80beafa13aa3d5d1dde9ea9fa`; all existing rendered service definitions and nine running container IDs remained unchanged.
- Restricted pre-change backups: `/root/dispatcharr-predeploy-20261231-114850` in VM 128 (Compose base and private env).
- Initial restart loop resolved by setting only the local app-data directory to 1000:1000, mode 0750. After manual restart, restart count 0 and HTTP 200 both locally and from Plex VM 114.
- Confirmed container mounts: local `/data` and `/mnt/Jestertek/Recordings/Dispatcharr` at `/data/recordings`; test write on TrueNAS succeeded. Free RAM after initialization: about 2.8 GiB available.
- UI reached superuser setup at http://10.20.60.39:9191/. Admin, source, guide, internal DNS and Plex tuner/DVR configuration are pending; live stream playback not yet tested.

## Rollback

Use the same Compose file list, project and profile to stop only dispatcharr.
Keep its data and recordings. Restore backed-up base file and env only if
required; don't revert unrelated subsequent changes. Never run project-wide
down. Before any image update back up the database consistently; restore the
matching database if rolling back across a schema migration.
