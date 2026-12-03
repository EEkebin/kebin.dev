# kebin.dev

Homepage and the full self-hosted media stack behind it, as code.

```
site/          the homepage served at https://kebin.dev (static HTML + htmx status), sections /media/, /media/arr/, /ai/, /system/
infra/web/     nginx reverse proxy with HTTP/3, TLS, and the tiny status endpoint
infra/media/   podman-compose stack: Jellyfin, Seerr, *arr, qBittorrent, Tdarr, Navidrome, FileBrowser, Nextcloud
infra/ai/      llama-swap model router, OpenCode web, ComfyUI, Tinyauth on the GPU VM
infra/security/ CyberStrikeAI pentest platform (sec.kebin.dev) on the cyber VM
site/cli/      one-line installers that set up the OpenCode CLI against ai.kebin.dev
docs/          architecture, port map, runbooks
```

## How it fits together

```
 internet -> media 10.0.10.30 (nginx, HTTP/3, wildcard TLS)
               |-- media apps, three V100s, model router and ComfyUI
               |-- Tinyauth, search, Gemini gateway and PostgreSQL
               |-- sec.kebin.dev -> cyber VM 10.0.10.100 (CyberStrikeAI)
               +-- NAS 10.0.10.10:/srv/tank/storage mounted at /mnt/storage
```

Requests flow Seerr → Radarr/Sonarr → Prowlarr indexers → qBittorrent → hardlink into `Media/Movies|TV` → Jellyfin rescans. See [docs/architecture.md](docs/architecture.md).

## Deploy the homepage

On media, once: `git clone https://github.com/eekebin/kebin.dev /srv/kebin.dev && /srv/kebin.dev/infra/web/deploy.sh --no-pull`.
After that, every update is `sudo /srv/kebin.dev/infra/web/deploy.sh` (pulls, syncs `site/`, installs nginx configs, restarts the status service).

## Bring up the media stack

`infra/media/README.md` covers the host prerequisites (driver, container toolkit, NFS). Then:

```
sudo infra/media/bootstrap.sh        # folders, generated secrets, containers
sudo infra/media/scripts/wire.sh     # connect the apps to each other
sudo infra/media/scripts/wire.sh --credentials
```

## Turned-off services

Turned off on 2026-12-02 on purpose, to stay off across reboots and weekly updates until asked to bring them back. Nothing was deleted: every app's data and config is still in place.

| Service | Where it ran | What keeps it off |
|---|---|---|
| Nextcloud (cloud.kebin.dev) with its db, redis and cron | media VM | `profiles: ["off"]` in `infra/media/compose.yml`, containers removed |
| File Browser (files.kebin.dev) | media VM | same |
| Navidrome (music.kebin.dev) | media VM | same |
| Audiobookshelf (books.kebin.dev) | media VM | same |
| Shelfmark (shelfmark.kebin.dev) | media VM | same |
| Lidarr (lidarr.kebin.dev) | media VM | same; `rss-daily.sh` no longer pings it |
| aria2 + AriaNg (downloads.kebin.dev) | media VM | same |
| Tdarr (tdarr.kebin.dev), added 2026-12-02 | media VM | same |
| archive.org helper (downloads.kebin.dev/ia/) | media VM | `media-ia-queue.service` disabled |
| OpenCode web (code.kebin.dev) | ai VM | `opencode-web.service` disabled; `ai-update.sh` only restarts it when enabled. The CLI installers (kebin.dev/cli) are separate and still work |
| Humanize (humanize.kebin.dev) | ai VM | `humanizer.service` disabled |
| SillyTavern (tavern.kebin.dev) | ai VM | Quadlet renamed to `~/.config/containers/systemd/sillytavern.container.off` |
| Share (share.kebin.dev) | web VM | `deploy.sh` keeps `kebin-share.service` disabled |
| Proxmox (pve.kebin.dev) | web VM proxy to the host | proxy removed; the host itself is untouched |

For all of them, the nginx site is parked in `infra/web/nginx/disabled/` (`deploy.sh` deletes any live copy), the dashboard card and status check are gone, and the Porkbun A record was deleted.

The media scripts skip `off` services: `update.sh` does not pull or recreate them, `revive.sh` does not bring them back.

To turn one back on:

1. Add the Porkbun A record again (`<name>.kebin.dev`, the home IPv4, TTL 600).
2. `git mv infra/web/nginx/disabled/<name>.kebin.dev.conf infra/web/nginx/conf.d/`, put its card back in `site/` and its name back in the group list in `infra/web/status/status.py` (all of these are in git history), then deploy the web VM.
3. Start the service:
   - media VM: delete its `profiles: ["off"]` line, copy `compose.yml` to `/srv/media/`, then `sudo podman-compose up -d <service>` from `/srv/media`. For the archive.org helper: `sudo systemctl enable --now media-ia-queue`. For Lidarr, also restore the last line of `rss-daily.sh`.
   - ai VM: `systemctl --user enable --now opencode-web` or `humanizer`. For SillyTavern, rename the `.off` file back to `.container`, then `systemctl --user daemon-reload && systemctl --user start sillytavern`.
   - Share: restore the `kebin-share.service` lines in `infra/web/deploy.sh`.

## Secrets

Nothing sensitive lives in this repo. `bootstrap.sh` generates `/srv/media/.env` on first run; the *arr API keys are created by the apps themselves. `.gitignore` blocks `.env`, `CREDENTIALS.md`, databases and runtime config directories. Where each secret lives on the web VM is in [infra/web/README.md](infra/web/README.md). Weekly automatic updates: [docs/runbooks/updates.md](docs/runbooks/updates.md).
