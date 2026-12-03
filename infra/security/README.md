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

## Layout

```
/srv/cyberstrike/compose.yml          container definition (this directory)
/srv/cyberstrike/.env                 image, port, plain-HTTP switch (no secrets)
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

# upgrade (image mode; the in-app "one-click update" points at the Sycun repo):
podman pull ${CSAI_IMAGE} && systemctl --user restart cyberstrike
```

Back up `/srv/cyberstrike/data/` before an upgrade if the database matters.
