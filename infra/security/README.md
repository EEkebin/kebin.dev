# CyberStrikeAI on the cyber VM (10.0.10.100)

[CyberStrikeAI](https://github.com/Sycun/CyberStrikeAI) (Apache-2.0) runs here
as a single rootless podman container: the **Kali flavor** of
`ghcr.io/sycun/cyberstrikeai` with the full offensive toolchain (nmap, nuclei,
sqlmap, ffuf, gobuster, hydra, ...). The web UI is public at
**https://sec.kebin.dev**: media VM nginx -> Tinyauth -> 10.0.10.100:8080.

The original upstream project (AIPentest/CyberStrikeAI) went closed-source in
late 2026; this is the open-source branch maintained by a former core
maintainer, tracked by the in-app one-click update (`update.repo` in
`config.yaml`).

## Image

As of 2026-12-03 the upstream `ghcr.io/sycun/cyberstrikeai` package is not
published (their docker-publish workflow has been failing since v1.8.3), so the
image is **built locally on the VM** from the v1.8.3 Dockerfile and tagged as
`ghcr.io/sycun/cyberstrikeai:kali` — compose and .env stay unchanged. Source
lives in `/srv/cyberstrike/src`.

## Interface language

The UI defaults to Chinese and the language choice is stored per-browser
(localStorage), so it can't be pinned server-side. The fork's shipped English
pack was incomplete (~350 `t()` keys missing, plus hardcoded Chinese on the
dashboard and layout), so we keep `frontend-english.patch` in this directory:
it adds the missing `en-US.json`/`zh-CN.json` entries and translates the
hardcoded strings. The image is built with that patch applied and
`--build-arg BUILD_FRONTEND=true`, which recompiles the frontend. To use
English: sign in, click the **globe icon** in the top bar (or System settings
-> Appearance) and pick **English**.

## Layout

```
/srv/cyberstrike/compose.yml          container definition (this directory)
/srv/cyberstrike/.env                 image, port, plain-HTTP switch (no secrets)
/srv/cyberstrike/src/                 CyberStrikeAI v1.8.3 source (build context)
/srv/cyberstrike/frontend-english.patch   English-UI patch, applied before each build
/srv/cyberstrike/data/config/         config.yaml (model channels; seed from this repo)
/srv/cyberstrike/data/data/           SQLite databases, Pi sessions, TLS dir
/srv/cyberstrike/data/{chat_uploads,log,tmp,knowledge_base}/
/srv/cyberstrike/.admin-password      initial admin password, chmod 600
~/.config/systemd/user/cyberstrike.service   user unit, lingering enabled
```

## Model

The default channel points at **llama-swap on the media VM**
(`http://10.0.10.30:8086/v1`, model `qwen3.8-27b-abliterated`, unauthenticated
on the LAN). Adding or changing channels is done in the web UI:
**System settings -> Model channels** (any OpenAI-compatible or Claude
endpoint), then set the new channel as default. The config directory is
bind-mounted, so UI edits survive image upgrades.

## Operations

```sh
systemctl --user status cyberstrike      # service state
podman logs -f cyberstrike-ai            # container log (initial admin password is printed here)
podman exec cyberstrike-ai cyberstrike-ai --reset-admin-password   # forgot the admin password

# upgrade (local-build mode): refresh the source, re-apply our patch, rebuild, restart
cd /srv/cyberstrike && rm -rf src && mkdir src
curl -fsSL https://github.com/Sycun/CyberStrikeAI/archive/refs/tags/v1.8.3.tar.gz | tar xz -C src --strip-components=1
( cd src && patch -p1 < ../frontend-english.patch )
podman build --target kali --build-arg BUILD_FRONTEND=true -t ghcr.io/sycun/cyberstrikeai:kali src/
systemctl --user restart cyberstrike
```

Once upstream publishes the GHCR image again, the upgrade collapses back to
`podman pull ${CSAI_IMAGE} && systemctl --user restart cyberstrike`.

Back up `/srv/cyberstrike/data/` before an upgrade if the database matters.

## OSINT pipe

`osint/` holds a self-hosted OSINT front-end ([web-check](https://github.com/lissy93/web-check)
+ theHarvester) wrapped as a streamable-HTTP MCP bridge and registered in
CyberStrikeAI as the external MCP server **osint** (`osint_website` /
`osint_domain`). It feeds the passive "wide" layer upstream of the agent's
active recon. Deploy with `osint/deploy.sh` on the VM; see
`osint/README.md` for topology, operations and tuning.
