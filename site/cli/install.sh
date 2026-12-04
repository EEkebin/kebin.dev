#!/usr/bin/env bash
# Installs the OpenCode CLI and points it at the kebin.dev model server.
#   curl -fsSL https://kebin.dev/cli/install.sh | bash
#   AIBOX_KEY=... curl -fsSL https://kebin.dev/cli/install.sh | bash   (non-interactive)
set -euo pipefail
API="https://ai.kebin.dev/v1"
SEARCH="https://search.kebin.dev"
CFG_DIR="$HOME/.config/opencode"
CFG="$CFG_DIR/opencode.json"

say() { printf '\033[1;33m%s\033[0m\n' "$*"; }

say "1/3  OpenCode"
# OpenCode 1 and 2 share the `opencode` command, so a package-managed 1.x has to go first (the V2 installer replaces a curl-installed one).
oc_ver=""
command -v opencode >/dev/null 2>&1 && oc_ver=$(opencode --version 2>/dev/null | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1 || true)
if [ -n "$oc_ver" ] && [ "${oc_ver%%.*}" -ge 2 ]; then
  echo "already installed: OpenCode $oc_ver"
else
  if [ -n "$oc_ver" ]; then
    echo "replacing OpenCode $oc_ver with OpenCode 2"
    if command -v npm >/dev/null 2>&1 && npm ls -g opencode-ai >/dev/null 2>&1; then npm uninstall -g opencode-ai >/dev/null 2>&1 || true; fi
    if command -v brew >/dev/null 2>&1 && brew list opencode >/dev/null 2>&1; then brew uninstall opencode >/dev/null 2>&1 || true; fi
  fi
  curl -fsSL https://opencode.ai/v2/install | bash
  export PATH="$HOME/.opencode/bin:$PATH"
  hash -r 2>/dev/null || true
fi

say "2/3  API key"
KEY="${AIBOX_KEY:-}"
if [ -z "$KEY" ] && [ -t 0 ]; then read -r -p "Paste the ai.kebin.dev API key: " KEY; fi
if [ -z "$KEY" ] && [ -r /dev/tty ]; then read -r -p "Paste the ai.kebin.dev API key: " KEY < /dev/tty; fi
[ -n "$KEY" ] || { echo "no key given; set AIBOX_KEY=... and rerun" >&2; exit 1; }
case "$KEY" in *[!A-Za-z0-9._~+/=-]*) echo "that key has unexpected characters; paste it exactly as shown on kebin.dev/cli" >&2; exit 1 ;; esac
code=$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $KEY" "$API/models" || true)
[ "$code" = 200 ] || { echo "key rejected by $API (HTTP $code)" >&2; exit 1; }
echo "key accepted"
scode=$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $KEY" "$SEARCH/health" || true)
[ "$scode" = 200 ] && echo "web search reachable" || echo "warning: $SEARCH answered HTTP $scode, web search may not work right now"

say "3/3  config -> $CFG"
mkdir -p "$CFG_DIR"
[ -f "$CFG" ] && cp "$CFG" "$CFG.bak.$(date +%s)"
cat > "$CFG" <<JSON
{
  "\$schema": "https://opencode.ai/config.json",
  "model": "aibox/qwen4-35b-a3b",
  "provider": {
    "aibox": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "kebin.dev (ai.kebin.dev)",
      "options": { "baseURL": "$API", "apiKey": "$KEY" },
      "models": {
        "qwen4-35b-a3b": {
          "name": "Qwen4 35B A3B (vision, 256K)",
          "attachment": true,
          "modalities": { "input": ["text", "image"], "output": ["text"] },
          "limit": { "context": 262144, "output": 32768 }
        },
        "qwen4-auto": {
          "name": "Qwen4 Auto (shared 256K, 8 slots)",
          "attachment": true,
          "modalities": { "input": ["text", "image"], "output": ["text"] },
          "limit": { "context": 262144, "output": 32768 }
        },
        "qwen4-35b-a3b-2x128k": {
          "name": "Qwen4 35B A3B (2 x 128K)",
          "attachment": true,
          "modalities": { "input": ["text", "image"], "output": ["text"] },
          "limit": { "context": 131072, "output": 32768 }
        },
        "qwen4-35b-a3b-4x64k": {
          "name": "Qwen4 35B A3B (4 x 64K)",
          "attachment": true,
          "modalities": { "input": ["text", "image"], "output": ["text"] },
          "limit": { "context": 65536, "output": 16384 }
        },
        "qwen4-35b-a3b-8x32k": {
          "name": "Qwen4 35B A3B (8 x 32K)",
          "attachment": true,
          "modalities": { "input": ["text", "image"], "output": ["text"] },
          "limit": { "context": 32768, "output": 8192 }
        },
        "qwen3.8-27b-abliterated": {
          "name": "Qwen3.8 27B abliterated (vision, 262K, uncensored)",
          "attachment": true,
          "modalities": { "input": ["text", "image"], "output": ["text"] },
          "limit": { "context": 262144, "output": 32768 }
        },
        "inkling-2-mini": {
          "name": "Inkling 2 Mini (vision, 128K)",
          "attachment": true,
          "modalities": { "input": ["text", "image"], "output": ["text"] },
          "limit": { "context": 131072, "output": 32768 }
        }
      }
    }
  },
  "mcp": {
    "searxng": {
      "type": "remote",
      "url": "$SEARCH/mcp",
      "headers": { "Authorization": "Bearer $KEY" },
      "oauth": false,
      "enabled": true,
      "timeout": 60000
    }
  },
  "permission": { "webfetch": "allow", "websearch": "deny", "searxng_*": "allow", "external_directory": "ask" }
}
JSON
chmod 600 "$CFG"
echo
say "done. open a project folder and run:  opencode"
echo "switch models inside OpenCode with /models. Web search (searxng_web_search) and page fetch are on. Re-run this script any time to update."
command -v opencode >/dev/null 2>&1 || echo "note: open a new terminal so 'opencode' is on your PATH."
