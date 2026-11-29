#!/usr/bin/env python3
"""Convert a UI-format ComfyUI workflow to API format and run it.

Usage:  python3 run-workflow.py <workflow.json> [timeout-seconds]

Loads the workflow from disk, converts the live (non-bypassed) nodes into a
/prompt payload using the server's own object_info schemas, queues it, and
polls the history until it finishes. Prints the outputs when done.
"""
import json
import os
import sys
import time
import urllib.request

BASE = "http://localhost:8188/"


def get(url):
    with urllib.request.urlopen(BASE + url, timeout=120) as r:
        return json.load(r)


def schema_default(v):
    """Pull a usable default out of a raw object_info parameter spec."""
    if isinstance(v, list):
        if len(v) >= 2 and isinstance(v[1], dict):
            d = v[1].get("default")
            if d is not None:
                return d
            opts = v[1].get("options")
            if isinstance(opts, list) and opts:
                return opts[0].get("key") if isinstance(opts[0], dict) else opts[0]
        return v[0]
    return None


def coerce_bool(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        return v.strip().lower() not in ("false", "0", "no", "off", "")
    return bool(v)


TYPE_TAGS = set((
    "COMBO INT FLOAT BOOLEAN STRING COMFY_DYNAMICCOMBO_V3 COMFY_MATCHTYPE_V3 "
    "IMAGE MASK MODEL CLIP VAE LATENT CONDITIONING SAMPLER GUIDER GUIDES "
    "GUIDER_PARAMETERS AUDIO VIDEO OPTIONS MULTI NOISE"
).split())


def widget_kind(pdef):
    """Whether a schema parameter owns a widget slot (and which kind)."""
    if isinstance(pdef, str):
        return "scalar" if pdef in ("INT", "FLOAT", "BOOLEAN", "STRING") else "input"
    if isinstance(pdef, list) and pdef:
        t = pdef[0]
        if isinstance(t, list):
            return "combo"  # [options, config]
        if isinstance(t, (int, float)):
            return "combo"  # options like ["auto", 8, 10]
        if isinstance(t, str):
            if t == "COMBO":
                return "combo"
            if t == "COMFY_AUTOGROW_V3":
                return "autogrow"
            if t == "COMFY_DYNAMICCOMBO_V3":
                return "dynamic"
            if t in ("INT", "FLOAT", "BOOLEAN", "STRING"):
                return "scalar"
            if t in TYPE_TAGS:
                return "input"
            return "combo"  # bare list of option strings
    return "input"


def convert(ui):
    """UI-format graph (nodes/links) -> API-format prompt dict.

    Widget values occupy a slot for every widget-bearing parameter, even
    when that parameter is currently linked (the UI keeps the hidden value).
    """
    info = get("object_info")
    links = {l[0]: l for l in ui.get("links", [])}  # link id -> [src, src_slot, dst, dst_slot, type]
    prompt = {}
    for n in ui["nodes"]:
        if n.get("mode", 0) != 0:
            continue  # bypassed/-muted
        t = n["type"]
        if t not in info:
            raise SystemExit("unknown node type: %s" % t)
        spec = info[t]["input"]
        req, opt = spec.get("required", {}), spec.get("optional", {})
        # schema order: required first, then optional (widget order)
        params = list(req) + list(opt)
        linked = {}
        for inp in n.get("inputs", []):
            if inp.get("link") is not None:
                linked[inp["name"]] = inp["link"]
        widgets = list(n.get("widgets_values", []))
        wi = 0
        inputs = {}
        for p in params:
            pdef = req.get(p, opt.get(p))
            kind = widget_kind(pdef)
            is_bool = pdef == "BOOLEAN" or (isinstance(pdef, list) and bool(pdef) and pdef[0] == "BOOLEAN")
            if kind == "input":
                if p in linked:
                    lid = linked[p]
                    inputs[p] = [str(links[lid][1]), links[lid][2]]
                # unlinked input-only params are optional; omit them
                continue
            if kind == "autogrow":
                # expandable option group: hidden state widget, no API value
                if wi < len(widgets):
                    wi += 1
                continue
            # widget-bearing params always consume a widget slot, even when
            # currently linked (the UI keeps the hidden widget value)
            if kind == "dynamic":
                opts = pdef[1].get("options") or [{}]
                if wi < len(widgets):
                    key = widgets[wi]
                    wi += 1
                else:
                    key = opts[0].get("key")
                o = next((x for x in opts if x.get("key") == key), None)
                # API format: the combo key under the param name, sub-values
                # under dotted keys ("param.sub")
                if p not in linked:
                    inputs[p] = key
                for sp, sv in (o.get("inputs", {}).get("required", {}) if o else {}).items():
                    inputs["%s.%s" % (p, sp)] = (
                        widgets[wi] if wi < len(widgets) else schema_default(sv))
                    wi += 1
                continue
            else:
                val = widgets[wi] if wi < len(widgets) else schema_default(pdef)
                wi += 1
                if is_bool:
                    val = coerce_bool(val)
                # the seed widget pair carries a UI-only "control_after_generate"
                # combo (fixed/randomize/increment) that has no API input
                if (p == "seed" and wi < len(widgets)
                        and widgets[wi] in ("fixed", "randomize", "increment")):
                    wi += 1
            if p in linked:
                lid = linked[p]
                inputs[p] = [str(links[lid][1]), links[lid][2]]
            else:
                inputs[p] = val
        prompt[str(n["id"])] = {"class_type": t, "inputs": inputs}
    return prompt


def main():
    wf_path = sys.argv[1]
    timeout = int(sys.argv[2]) if len(sys.argv) > 2 else 3600
    ui = json.load(open(wf_path))
    # UI-format graphs (nodes/links) are converted; API-format prompts
    # ({id: {class_type, inputs}}) are used as-is
    prompt = convert(ui) if "nodes" in ui else ui
    if os.environ.get("DRY"):
        print(json.dumps(prompt, indent=1))
        return
    body = json.dumps({"prompt": {"number": 1, "class_type": "Seed", "inputs": {}}
                       if False else prompt, "frontmatter": {}}).encode()
    req = urllib.request.Request(BASE + "prompt", data=body,
                                 headers={"Content-Type": "application/json"})
    try:
        r = json.load(urllib.request.urlopen(req, timeout=60))
    except urllib.error.HTTPError as e:
        print("QUEUED ERROR:", e.code, e.read().decode()[:2000])
        sys.exit(1)
    pid = r.get("prompt_id")
    print("prompt_id:", pid, "nodes:", len(prompt), flush=True)
    t0 = time.time()
    while time.time() - t0 < timeout:
        time.sleep(10)
        h = get("history/%s" % pid)
        if pid in h:
            st = h[pid]
            if st.get("status", {}).get("completed"):
                outs = st.get("outputs", {})
                print("DONE in %.0fs" % (time.time() - t0), flush=True)
                for nid, o in outs.items():
                    for k in ("images", "gifs", "videos"):
                        for item in o.get(k, []) or []:
                            print("  out %s: %s" % (k, item), flush=True)
                sys.exit(0)
            if st.get("status", {}).get("status_str") == "error":
                print("ERROR:", json.dumps(st.get("status", {}))[:2000])
                for nid, o in st.get("outputs", {}).items():
                    if "messages" in o:
                        print(json.dumps(o["messages"])[:2000])
                sys.exit(1)
        print("  ... running %.0fs" % (time.time() - t0), flush=True)
    print("TIMED OUT after %ds (prompt still queued/running: %s)" % (timeout, pid))
    sys.exit(2)


if __name__ == "__main__":
    main()
