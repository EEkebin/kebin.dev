# OSINT pipe (web-check + MCP bridge) for CyberStrikeAI

A self-hosted OSINT front-end, wired into CyberStrikeAI as an **external
MCP server** so the Kali agent can gather OSINT mid-assessment with two
extra tools: `osint_website(url)` and `osint_domain(domain)`.

This is the *feeder* layer of the pentest loop, upstream of the active
recon/exploit the agent already does with nmap / nuclei / ffuf:

```
OSINT (passive, wide)  ->  Recon (active, narrow)  ->  Exploit -> Validate -> Report
```

## What it is

- **web-check** ([lissy93/web-check](https://github.com/lissy93/web-check),
  ~35k★, Apache-2.0): an all-in-one, self-hosted website OSINT server.
  No API keys needed for its core: DNS, geolocation/ASN, certificate
  transparency subdomains, SSL, tech stack, open ports, security headers,
  breach history, robots, mail config, archive history. Key-gated extras
  (Shodan, Google, …) are simply reported as `skipped` when the key is
  absent — the sweep never fails on a missing key.
- **theHarvester**: passive email / person / subdomain harvesting from CT
  logs, certspotter, dnsdumpster, wayback and search engines.
- **the bridge** (`server.py`, ~250 lines of Python, FastMCP): a tiny
  *streamable-HTTP* MCP server that wraps the two above and returns
  **summarized** JSON (lists clipped, key-gated sections annotated) so it
  stays compact enough to be useful inside an LLM context.

## Topology

```
 cyber VM 10.0.10.100
 +---------------------------------------------------------------+
 |  [web-check] :8900  (OSINT server)                            |
 |        ^                                                      |
 |        | http://web-check:3000  (podman net 'osint')          |
 |  [osint-mcp] :8910  (MCP bridge, this server.py)              |
 |        ^                                                      |
 |        | http://host.docker.internal:8910/mcp                 |
 |  [cyberstrike-ai] :8080   <- external MCP 'osint' (connected) |
 +---------------------------------------------------------------+
```

All three are rootless podman containers. `web-check` and `osint-mcp`
share the `osint` podman network; CyberStrikeAI reaches the bridge through
the host (`host.docker.internal:8910`).

## Files

```
server.py     the FastMCP bridge (two read-only tools)
Dockerfile    python:3.13-slim + fastmcp + httpx + theHarvester
deploy.sh     idempotent deploy: network, containers, MCP registration
```

## Deploy / redeploy

On the cyber VM, as the `user` account (needs the sudo password only to
first create `/srv/osint/bridge`):

```sh
# one-time: place the build context
sudo mkdir -p /srv/osint/bridge && sudo chown $USER /srv/osint/bridge
cp server.py Dockerfile /srv/osint/bridge/

# deploy or redeploy everything (idempotent)
./deploy.sh
```

`deploy.sh` pulls `ghcr.io/lissy93/web-check:latest`, builds
`osint-bridge:local`, (re)starts both containers, then logs into
CyberStrikeAI and registers/updates the external MCP named **osint** at
`http://host.docker.internal:8910/mcp`. The login password is read from
`/srv/cyberstrike/.admin-password` (line 2).

After a successful run the registration status is
`{"status":"connected","tool_count":2}`.

## Using it

In the CyberStrikeAI UI the bridge shows up under **System settings ->
External MCP** (or wherever external MCP servers are listed) as `osint`
with 2 tools. Once *enabled*, the agent can call it during a chat:

```
> Do an OSINT sweep of https://kebin.dev, then tell me what attack surface
  that opens up.
```

The agent calls `osint_website`, gets the summarized JSON, and reasons over
it. For a bare domain (no site yet) it uses `osint_domain`.

To feed OSINT into the normal workflow: the discovered subdomains / hosts /
emails are just facts the agent can push into the project's **Assets** /
**Facts**, then assess with nuclei / nmap as usual.

## Operations

```sh
podman logs -f web-check     # OSINT server log
podman logs -f osint-mcp     # bridge log
curl -s http://127.0.0.1:8900/healthz          # web-check health
# raw sweep (no MCP), e.g. for a quick manual check:
curl -s "http://127.0.0.1:8900/api?url=https://kebin.dev" | python3 -m json.tool | head

# remove the MCP registration without touching the containers
TOKEN=$(curl -s -X POST http://127.0.0.1:8080/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"<pw>"}' | python3 -c 'import json,sys;print(json.load(sys.stdin)["token"])')
curl -s -X POST http://127.0.0.1:8080/api/external-mcp/osint/stop -H "Authorization: Bearer $TOKEN"
```

## Tuning / environment (bridge)

| Var | Default | Meaning |
|---|---|---|
| `WEBCHECK_URL` | `http://web-check:3000` | base URL of the OSINT server |
| `OSINT_PORT` | `8910` | bridge listen port |
| `OSINT_MAX_LIST` | `25` | max items per list in the summary |
| `OSINT_WEBCHECK_TIMEOUT` | `240` | per-sweep timeout, seconds |

## API keys (optional, later)

web-check's keyless core is enough for lab targets. To unlock the deeper
sources, add free-tier keys to the `web-check` container env (then
`podman start web-check`), e.g. `SHODAN_API_KEY`, `GOOGLE_CLOUD_API_KEY`.
The bridge surfaces any still-skipped, key-gated sections as
`skipped_needing_api_keys` in the summary, so the agent knows what it's
missing.

## Notes / gotchas

- FastMCP v2+ dropped the mutable `mcp.settings`; host/port are passed to
  `mcp.run(transport="streamable-http", host=..., port=...)` (works on
  v1 and v2). Pinned nothing — the bridge rebuilds from source each deploy.
- **Don't `pip install theHarvester` from PyPI** — that name is a 0.0.1
  placeholder with no CLI (this bit us: `osint_domain` silently failed and
  the agent fell back to manual probes). The real tool is installed from the
  GitHub release tag (currently 4.11.1, requires Python >=3.12).
- theHarvester **v4 CLI is not backward compatible**: `-f` now takes an
  output file *base* (it writes `<base>.json` + `<base>.xml`) and strips the
  last dot-segment of that base, and `-n` now means `--dns-lookup`. The
  bridge therefore passes a dot-free absolute base (`/app/harvest/<domain>`)
  and parses the v4 JSON keys (`emails`, `hosts`, `ips`, `people`,
  `interesting_urls`, `asns`, ...).
- The bridge is read-only: both tools return data, they never write to the
  target. That's why it's safe to auto-run, and why no HITL approval is
  required for it (it still shows a tool-call card, though).
- `host.docker.internal` resolves inside the CyberStrikeAI container
  (slirp4netns). Don't point the MCP `url` at `127.0.0.1` — that would be
  the bridge's own loopback, not the host's.
