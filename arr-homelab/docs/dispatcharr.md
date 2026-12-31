# Dispatcharr live TV integration

Operations repository: https://github.com/Jestel2/dispatcharr

The ARR Compose file is the sole source of truth for the service. The stable
upstream 0.35.1 image is pinned to the published multi-architecture digest
(`sha256:0885574e929b77e7b7d2f5ab9715b0b731dc84757411a9543aeb6acef35673f5`), not the mutable latest tag.
See https://github.com/Dispatcharr/Dispatcharr/pkgs/container/dispatcharr/versions
and https://dispatcharr.github.io/Dispatcharr-Docs/installation/.

## Rollout (not yet deployed)

1. Confirm the active ARR host (VM 128 was planned; the older Git inventory
   lists 10.20.60.13). Use the existing host's actual Compose project and file.
   Confirm the live Compose configuration matches Git or reconcile differences
   first. Do not overwrite unknown live configuration.
2. Confirm sufficient CPU/RAM, free local disk, and no TCP 9191 listener.
   Confirm `/mnt/Media` is the intended, mounted TrueNAS media share using
   `findmnt -T /mnt/Media` and `mountpoint -q /mnt/Media`; stop if not.
3. On the confirmed host, create
   `/opt/docker-stacks/arr-stack/config/dispatcharr` on local storage and
   `/mnt/Media/Recordings/Dispatcharr` on the mounted share. Verify write
   permissions for the upstream container and do not recursively chmod/chown
   the share. Database state must stay local, not on CIFS.
4. Install the reviewed service stanza in the live Compose file, preserving
   existing services and secret rendering. The default port binds loopback
   only; for Plex connectivity persist DISPATCHARR_BIND_IP=<verified ARR LAN
   address> in the host's rendered environment template or managed environment
   and restrict TCP 9191 to authorized LAN clients/Plex at the firewall. No
   public port forward or Cloudflare route. If a reverse proxy is later used,
   configure explicit trusted proxies per upstream docs.
5. From the live stack directory, render secrets and start ONLY Dispatcharr:

   ```bash
   cd /opt/docker-stacks/arr-stack
   sudo ./scripts/render-arr-env.sh
   sudo docker compose --env-file /run/arr-stack.env --profile live-tv config --quiet
   sudo docker compose --env-file /run/arr-stack.env --profile live-tv pull dispatcharr
   sudo docker compose --env-file /run/arr-stack.env --profile live-tv up -d --no-deps dispatcharr
   sudo docker compose --env-file /run/arr-stack.env ps dispatcharr
   sudo rm -f /run/arr-stack.env
   ```

   Remove the temporary env file even if a step fails. Do not print it or
   resolved Compose output into logs. A normal ARR redeploy without the
   live-tv profile won't start this optional service. For future Dispatcharr
   updates, explicitly target the service as above.
6. Confirm HTTP response on the configured address, initialize admin from the
   LAN or a local SSH tunnel, enter authorized provider and guide credentials
   in the UI, and verify playback. Use 1Password to retain credentials and
   restrict access to application state/backups; never commit them.
7. In Plex Live TV & DVR, add the HDHomeRun URL copied from Dispatcharr's
   Channels page, map the guide, then test one live stream and one recording.
   Verify storage is on TrueNAS if using Dispatcharr DVR. Choose Plex DVR or
   Dispatcharr DVR for each recording, not both unless intentional.
8. Optionally add an internal DNS record `dispatcharr.jestertek.cc` pointing
   to the verified host; no public exposure. DNS is not provisioned by Compose.

## Rollback and maintenance

Use the same live project, render the environment, and run
`sudo docker compose --env-file /run/arr-stack.env --profile live-tv stop dispatcharr`.
Remove the temporary env file. Existing ARR services must remain unchanged.
Do not use `down` or remove volumes. Keep /data and recordings; take consistent
application backups during a maintenance window before changing image digest.
Restore the matching database backup if rolling back across schema changes.
Confirm the preexisting ARR containers and their health states after rollout.
