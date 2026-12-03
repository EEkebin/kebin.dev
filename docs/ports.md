# Ports and names

| Public name | Backend | Notes |
|---|---|---|
| kebin.dev | web VM, `/var/www/kebin.dev` + `127.0.0.1:8765` for `/api/status` | homepage; sections at `/media/`, `/media/arr/`, `/ai/`, `/system/` |
| kebinimports.kebin.dev | web VM, `/var/www/kebin.dev/kebinimports` | kebinImports project page, static; `kebin.dev/kebinimports` redirects here |
| stream.kebin.dev | 10.0.10.30:8096 | Jellyfin, WebSocket |
| seerr.kebin.dev | 10.0.10.30:5055 | Seerr |
| sonarr.kebin.dev | 10.0.10.30:8989 | admin, behind Tinyauth, then the app's own login |
| radarr.kebin.dev | 10.0.10.30:7878 | admin, behind Tinyauth, then the app's own login |
| lidarr.kebin.dev | 10.0.10.30:8686 | admin, behind Tinyauth, then the app's own login **(turned off, see README)** |
| prowlarr.kebin.dev | 10.0.10.30:9696 | admin, behind Tinyauth, then the app's own login |
| bazarr.kebin.dev | 10.0.10.30:6767 | admin, behind Tinyauth, then the app's own login |
| qbittorrent.kebin.dev | 10.0.10.30:8080 | admin, behind Tinyauth, peer port 6881 tcp/udp is not forwarded |
| tdarr.kebin.dev | 10.0.10.30:8265 | admin, behind Tinyauth (Tdarr has no login of its own) **(turned off, see README)** |
| music.kebin.dev | 10.0.10.30:4533 | Navidrome **(turned off, see README)** |
| files.kebin.dev | 10.0.10.30:8090 | FileBrowser Quantum, uploads unlimited **(turned off, see README)** |
| cloud.kebin.dev | 10.0.10.30:8081 | Nextcloud, uploads unlimited, well-known redirects for CalDAV/CardDAV **(turned off, see README)** |
| books.kebin.dev | 10.0.10.30:13378 | Audiobookshelf, own user accounts **(turned off, see README)** |
| shelfmark.kebin.dev | 10.0.10.30:8084 | Shelfmark book/audiobook downloader, behind Tinyauth **(turned off, see README)** |
| auth.kebin.dev | 10.0.10.100:3000 | Tinyauth login page |
| code.kebin.dev | 10.0.10.100:4096 | OpenCode web, behind Tinyauth **(turned off, see README)** |
| comfy.kebin.dev | 10.0.10.30:8188 | ComfyUI, behind Tinyauth |
| tavern.kebin.dev | 10.0.10.100:8010 | SillyTavern, behind Tinyauth; the app itself only accepts the web VM **(turned off, see README)** |
| humanize.kebin.dev | 10.0.10.100:8095 | Humanizer page (rewrites a draft with the humanizer model), behind Tinyauth **(turned off, see README)** |
| pve.kebin.dev | https://10.0.0.200:8006 | Proxmox UI, behind Tinyauth, self-signed upstream **(turned off, see README)** |
| ai.kebin.dev | 10.0.10.30:8086 | llama-swap: `/v1/` needs the bearer key (`$ai_key_ok` from `/etc/nginx/secrets/ai-key-map.conf`), the dashboard at `/ui/` takes the key or a Tinyauth login |
| search.kebin.dev | 10.0.10.100:8888 and :8899 | SearXNG's page behind Tinyauth; `/mcp` and `/health` go to mcp-searxng with the same bearer key as ai.kebin.dev |
| kebin.dev/cli/ | static | OpenCode CLI installers; page behind Tinyauth with the API key filled in, scripts public |
| share.kebin.dev | web VM 127.0.0.1:8766 | send files between browsers (kebin-share.service), public, rate-limited **(turned off, see README)** |
| downloads.kebin.dev | 10.0.10.30:6880 (AriaNg), :6800 /jsonrpc (aria2 RPC), :8097 /ia/ (archive.org helper) | download portal, Tinyauth **(turned off, see README)** |
| vr.kebin.dev | 10.0.10.30:8000 | HLS for VRChat players, per-share tokens, no Tinyauth on purpose |
| artex.kebin.dev | 10.0.10.100:8787 | ARTEX autonomous pentest, behind Tinyauth |
| scope.kebin.dev | 10.0.10.100:8082 | ScopeSentry attack-surface management, behind Tinyauth; feeds ARTEX asset sync |

Internal only on the ai VM: PostgreSQL 10.0.10.100:5432 (LAN, VM LAN and WLAN, password), SearXNG 10.0.10.100:8888 (LAN), mcp-searxng 10.0.10.100:8899 (LAN, used by OpenCode on the VM and by nginx for search.kebin.dev), ARTEX 10.0.10.100:8787 (LAN), ScopeSentry 10.0.10.100:8082 (LAN) with its MongoDB 127.0.0.1:27017 and Redis 127.0.0.1:6379 loopback-only.

Router forwards: 80/tcp, 443/tcp, 443/udp to 10.0.10.20. Nothing else.

Container-to-container names (inside the podman network): `jellyfin`, `seerr`, `sonarr`, `radarr`, `lidarr`, `prowlarr`, `bazarr`, `qbittorrent`, `flaresolverr:8191`, `nextcloud-db`, `nextcloud-redis`.
