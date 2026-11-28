#!/usr/bin/env python3
"""Convert a UI-format ComfyUI workflow to API format and run it.

Usage:  python3 run-workflow.py <workflow.json> [timeout-seconds]

Loads the workflow from disk, converts the live (non-bypassed) nodes into a
/prompt payload using the server's own object_info schemas, queues it, and
polls the history until it finishes. Prints the outputs when done.
"""
import json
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


def convert(ui):
    """UI-format graph (nodes/links) -> API-format prompt dict."""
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
            if p in linked:
                lid = linked[p]
                inputs[p] = [str(links[lid][1]), links[lid][2]]
            elif (isinstance(pdef, list) and pdef and pdef[0] == "COMFY_DYNAMICCOMBO_V3"
                  and wi < len(widgets)):
                # one schema input the UI renders as a combo + its option's sub-widgets
                key = widgets[wi]
                wi += 1
                val = {p: key}
                o = next((x for x in (pdef[1].get("options") or []) if x.get("key") == key), None)
                if o:
                    subs = o.get("inputs", {}).get("required", {})
                    for sp in subs:
                        val[sp] = widgets[wi] if wi < len(widgets) else schema_default(subs[sp])
                        wi += 1
                inputs[p] = val
            elif wi < len(widgets):
                inputs[p] = widgets[wi]
                wi += 1
            else:
                inputs[p] = schema_default(pdef)
        prompt[str(n["id"])] = {"class_type": t, "inputs": inputs}
    return prompt


def main():
    wf_path = sys.argv[1]
    timeout = int(sys.argv[2]) if len(sys.argv) > 2 else 3600
    ui = json.load(open(wf_path))
    prompt = convert(ui)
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
