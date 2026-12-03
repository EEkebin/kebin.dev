#!/usr/bin/env python3
"""OSINT MCP bridge for CyberStrikeAI.

Exposes the self-hosted web-check server and theHarvester as two read-only
MCP tools (streamable HTTP) so the CyberStrikeAI agent can gather OSINT
mid-assessment without leaving the Kali container.

Tools:
  osint_website(url)    full website sweep via web-check (passive + light active)
  osint_domain(domain)  theHarvester sweep: emails, people, subdomains

Environment:
  WEBCHECK_URL   base URL of the web-check server (default http://web-check:3000)
  OSINT_PORT     listen port for this MCP server (default 8910)
"""

import json
import os
import re
import subprocess

import httpx
from fastmcp import FastMCP

WEBCHECK_URL = os.environ.get("WEBCHECK_URL", "http://web-check:3000")
MAX_LIST = int(os.environ.get("OSINT_MAX_LIST", "25"))
WEBCHECK_TIMEOUT = float(os.environ.get("OSINT_WEBCHECK_TIMEOUT", "240"))

mcp = FastMCP(
    "osint",
    instructions=(
        "Self-hosted OSINT (kebin lab, cyber VM 10.0.10.100). "
        "osint_website: passive + light-active sweep of a website — subdomains, "
        "tech stack, DNS, SSL, open ports, security headers, breaches, archives, "
        "mail config. osint_domain: theHarvester sweep of a domain — emails, "
        "people, subdomains from CT logs / certspotter / search engines. "
        "Use these before or during web assessments to expand the known attack surface."
    ),
)


def _clip(items, limit=MAX_LIST):
    items = [str(i) for i in (items or []) if i not in (None, "", "skipped")]
    extra = len(items) - limit
    return items[:limit], max(extra, 0)


def _section(data, key):
    v = data.get(key)
    if not isinstance(v, dict):
        return None
    if "skipped" in v:
        return ("skipped", str(v.get("skipped")))
    return ("ok", v)


def summarize_webcheck(url, data):
    out = {"target": url, "notes": []}

    def add(key, fn):
        s = _section(data, key)
        if s is None:
            return
        state, v = s
        if state == "ok":
            try:
                fn(v, out)
            except Exception as e:  # never let one section kill the summary
                out["notes"].append(f"{key}: parse error {e}")

    def f_status(v, o):
        o["up"] = v.get("isUp")
        o["http_code"] = v.get("responseCode")

    def f_location(v, o):
        o["location"] = {
            "ip": v.get("ip"),
            "city": v.get("city"),
            "country": v.get("country_name"),
            "org": v.get("org"),
            "asn": v.get("asn"),
        }

    def f_dns(v, o):
        dns = {}
        for rtype in ("A", "AAAA", "MX", "NS", "CNAME", "TXT", "SRV"):
            items, extra = _clip(v.get(rtype, []))
            if items:
                dns[rtype] = items + ([f"+{extra} more"] if extra else [])
        if dns:
            o["dns"] = dns

    def f_subdomains(v, o):
        items = v if isinstance(v, list) else v.get("subdomains", [])
        items, extra = _clip(items)
        o["subdomains"] = items + ([f"+{extra} more"] if extra else [])

    def f_ssl(v, o):
        o["ssl"] = {
            "issuer": (v.get("issuer") or {}).get("commonName") or v.get("issuer"),
            "san": v.get("subjectaltname"),
            "valid_to": v.get("valid_to"),
        }

    def f_tech(v, o):
        tech = []
        for t in v.get("technologies", []) or []:
            name = t.get("name") if isinstance(t, dict) else t
            if name:
                tech.append(name)
        items, extra = _clip(tech)
        o["tech_stack"] = items + ([f"+{extra} more"] if extra else [])

    def f_ports(v, o):
        items, extra = _clip(v.get("openPorts", []))
        o["open_ports"] = items + ([f"+{extra} more"] if extra else [])

    def f_headers(v, o):
        o["server_header"] = v.get("server")

    def f_httpsec(v, o):
        missing = [k for k, val in v.items() if val is False]
        if missing:
            o["missing_security_headers"] = missing

    def f_securitytxt(v, o):
        o["security_txt"] = v.get("isPresent")

    def f_breaches(v, o):
        breaches = v.get("breaches", []) or []
        if breaches:
            summary = []
            for b in breaches[:10]:
                summary.append({
                    "title": b.get("title"),
                    "date": b.get("date"),
                    "classes": (b.get("classes") or [])[:4],
                })
            o["breaches"] = summary

    def f_robots(v, o):
        rules, extra = _clip(v.get("robots", []))
        if rules:
            o["robots"] = rules + ([f"+{extra} more"] if extra else [])

    def f_mail(v, o):
        o["mail"] = {
            "mx": [str(m) for m in (v.get("mxRecords") or [])[:5]],
            "spf_records": v.get("spfLookups", 0),
            "dkim": bool(v.get("dkim")),
        }

    def f_archives(v, o):
        o["archive_first_seen"] = v.get("firstScan")
        o["archive_last_scan"] = v.get("lastScan")

    def f_trackers(v, o):
        items, extra = _clip(v.get("trackers", []))
        if items:
            o["trackers"] = items + ([f"+{extra} more"] if extra else [])

    def f_whois(v, o):
        o["whois"] = {k: v.get(k) for k in ("registrant", "registrar", "created", "expires") if v.get(k)}

    def f_links(v, o):
        ext, extra = _clip(v.get("external", []), 10)
        if ext:
            o["external_links"] = ext + ([f"+{extra} more"] if extra else [])

    add("status", f_status)
    add("location", f_location)
    add("dns", f_dns)
    add("subdomains", f_subdomains)
    add("ssl", f_ssl)
    add("tech-stack", f_tech)
    add("ports", f_ports)
    add("headers", f_headers)
    add("http-security", f_httpsec)
    add("security-txt", f_securitytxt)
    add("breaches", f_breaches)
    add("robots-txt", f_robots)
    add("mail-config", f_mail)
    add("archives", f_archives)
    add("trackers", f_trackers)
    add("whois", f_whois)
    add("linked-pages", f_links)

    # report which key-gated sections were skipped, so the agent knows what's missing
    skipped = [k for k, v in data.items()
               if isinstance(v, dict) and "skipped" in v and "requires" in str(v.get("skipped", ""))]
    if skipped:
        out["skipped_needing_api_keys"] = skipped
    return json.dumps(out, ensure_ascii=False, indent=1)


@mcp.tool()
def osint_website(url: str) -> str:
    """Full OSINT sweep of a website via self-hosted web-check: availability,
    geolocation/ASN, DNS records, certificate transparency subdomains, SSL
    certificate, tech stack, open ports, security headers, breach history,
    robots.txt, mail config, web archive history. Passive + light active.
    Returns a summarized JSON object (compact by design)."""
    try:
        r = httpx.get(f"{WEBCHECK_URL}/api", params={"url": url}, timeout=WEBCHECK_TIMEOUT)
        r.raise_for_status()
        return summarize_webcheck(url, r.json())
    except Exception as e:
        return json.dumps({"error": f"web-check sweep failed: {e}", "target": url})


HARVEST_DIR = "/app/harvest"


def _harvest_item(v):
    """theHarvester v4 emits some entries as dicts (people, asns); flatten for the summary."""
    if isinstance(v, dict):
        parts = [str(x) for x in v.values() if x not in (None, "")]
        return ", ".join(parts) if parts else str(v)
    return str(v)


@mcp.tool()
def osint_domain(domain: str) -> str:
    """OSINT sweep of a domain via theHarvester v4 (all passive sources: CT
    logs, certspotter, crt.sh, dnsdumpster, wayback, search engines, and more):
    emails, people, hostnames/subdomains, interesting URLs, ASNs. Returns a
    summarized JSON object. Slower than osint_website (up to ~2-3 min)."""
    domain = domain.strip().lower().strip(".")
    if not domain or " " in domain or "." not in domain:
        return json.dumps({"error": f"invalid domain: {domain!r}"})
    # no dots in the base: theHarvester does rsplit('.', 1) on the -f value,
    # so "kebin.dev" would land in kebin.json, not kebin.dev.json
    base = os.path.join(HARVEST_DIR, re.sub(r"[^a-z0-9]", "_", domain))
    try:
        os.makedirs(HARVEST_DIR, exist_ok=True)
        for ext in (".json", ".xml"):
            try:
                os.remove(base + ext)
            except OSError:
                pass
        proc = subprocess.run(
            # v4 CLI: -f takes an output file BASE (writes <base>.json + <base>.xml),
            # -q suppresses missing-API-key warnings. (-n means --dns-lookup in v4.)
            ["theHarvester", "-d", domain, "-b", "all", "-q", "-f", base],
            capture_output=True, text=True, timeout=300,
        )
        if os.path.exists(base + ".json"):
            raw = json.load(open(base + ".json", encoding="utf-8"))
            out = {"domain": domain}
            for key in ("emails", "hosts", "ips", "people", "interesting_urls",
                        "linkedin_people", "twitter_people", "asns"):
                if raw.get(key):
                    items = [_harvest_item(x) for x in raw[key]]
                    items, extra = _clip(items)
                    out[key] = items + ([f"+{extra} more"] if extra else [])
            if raw.get("shodan"):
                out["shodan"] = _harvest_item(raw["shodan"])
            return json.dumps(out, ensure_ascii=False, indent=1)
        return json.dumps({"error": "theHarvester ran but produced no result file",
                           "returncode": proc.returncode,
                           "stdout_tail": (proc.stdout or "")[-500:],
                           "stderr_tail": (proc.stderr or "")[-500:]})
    except Exception as e:
        return json.dumps({"error": f"theHarvester failed: {e}", "domain": domain})


if __name__ == "__main__":
    # host/port via constructor: works on FastMCP v1 and v2
    # (v2 dropped the mutable mcp.settings attribute)
    mcp.run(transport="streamable-http", host="0.0.0.0", port=int(os.environ.get("OSINT_PORT", "8910")))
