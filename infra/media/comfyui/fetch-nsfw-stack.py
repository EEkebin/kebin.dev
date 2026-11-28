#!/usr/bin/env python3
"""Fetch the LTX-2.3 video stack and NSFW image models onto the NAS.

Usage:  python3 fetch-nsfw-stack.py [dest-dir]
Default dest: /mnt/storage/AI/comfyui/models (flat, all model types).

Every file is downloaded with resume support and verified against the
publisher's SHA-256 (Hugging Face LFS oid, or Civitai's scan hash) before
it is moved into place. Re-running is idempotent.
"""
import concurrent.futures
import hashlib
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

HF = "https://huggingface.co/api/models/{repo}/tree/main?recursive=true&limit=1000"
CIVITAI = "https://civitai.com/api/v1/models/{mid}"

# (source, where to put it)
# HF entries:   ("hf", "repo", "path-in-repo", "dest-name")
# Civitai:      ("civitai", model-id, "file-name", "dest-name")
MANIFEST = [
    # -- LTX-2.3 video model (audio+video, distilled fp8) -------------------
    # The single distilled-fp8 checkpoint contains the DiT, the video VAE,
    # the audio VAE, the embeddings connectors and the vocoder (verified by
    # inspecting its key prefixes), so no separate VAE/connector files.
    ("hf", "Lightricks/LTX-2.3-fp8", "ltx-2.3-22b-distilled-fp8.safetensors", "ltx-2.3-22b-distilled-fp8.safetensors"),
    ("hf", "Comfy-Org/ltx-2", "split_files/text_encoders/gemma_3_12B_it_fp4_mixed.safetensors", "gemma_3_12B_it_fp4_mixed.safetensors"),
    # optional: uncensored text-encoder LoRA for the gemma encoder
    ("hf", "Comfy-Org/ltx-2", "split_files/loras/gemma-3-12b-it-abliterated_lora_rank64_bf16.safetensors", "gemma-3-12b-it-abliterated_lora_rank64_bf16.safetensors"),
    ("hf", "Lightricks/LTX-2.3", "ltx-2.3-spatial-upscaler-x2-1.1.safetensors", "ltx-2.3-spatial-upscaler-x2-1.1.safetensors"),
    ("hf", "Lightricks/LTX-2.3", "ltx-2.3-temporal-upscaler-x2-1.0.safetensors", "ltx-2.3-temporal-upscaler-x2-1.0.safetensors"),
    # -- video LoRAs ----------------------------------------------------------
    ("civitai", 1648982, "LTX23_nsfw_posing_nude_v1_11.safetensors", "LTX23_nsfw_posing_nude.safetensors"),
    ("civitai", 2344781, "LTX2.3-NSFWMOTION_00750.safetensors", "H3_LTX2.3_NSFW_motion.safetensors"),
    ("hf", "valiantcat/LTX-2.3-Transition-LORA", "ltx2.3-transition.safetensors", "ltx2.3-transition.safetensors"),
    # -- NSFW realistic images (SDXL) ----------------------------------------
    ("civitai", 133808, "pyros_nsfw_v05-step00160000.safetensors", "pyros_nsfw_v05.safetensors"),
    ("civitai", 144203, "NsfwPovAllInOneLoraSdxl-000009.safetensors", "NsfwPovAllInOneLoraSdxl-000009.safetensors"),
    ("civitai", 1363293, "natural breasts_epoch_5.safetensors", "natural-breasts-sdxl.safetensors"),
    ("civitai", 1200038, "org4smic_sdxl.safetensors", "org4smic-sdxl.safetensors"),
    ("hf", "TonariNoTaku/SDXL_sufficient_nudity", "nudity_v03XL_i1762_prod256n128b2_swn2_offset_e5.safetensors", "SDXL_sufficient_nudity_v03.safetensors"),
    # -- hentai (Pony Diffusion V6 XL) ----------------------------------------
    ("civitai", 257749, "v6.safetensors", "pony-v6.safetensors"),
    ("civitai", 352902, "PONYXL_STYLE_Gagala_ownwaifu.safetensors", "pony-style-gagala.safetensors"),
    ("civitai", 352902, "PONYXL_STYLE_Furry_Melonart_ownwaifu.safetensors", "pony-style-furry-melonart.safetensors"),
    ("civitai", 352902, "PONYXL_Shadman_ownwaifu.safetensors", "pony-style-shadman.safetensors"),
    ("civitai", 352902, "PONYXL_STYLE_iparupua_ownwaifu.safetensors", "pony-style-iparupua.safetensors"),
    ("civitai", 352902, "Zumi_Pony_XL_Artstyle.safetensors", "pony-style-zumi.safetensors"),
]


UA = "Mozilla/5.0 (X11; Linux x86_64) kebin-dev-fetch/1.0"
# Civitai requires auth on download URLs; set CIVITAI_TOKEN (never commit it)
TOKEN = os.environ.get("CIVITAI_TOKEN", "").strip()


def civitai_headers():
    h = {"User-Agent": UA}
    if TOKEN:
        h["Authorization"] = "Bearer " + TOKEN
    return h


def get_json(url):
    req = urllib.request.Request(url, headers=civitai_headers())
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def resolve(entry):
    kind = entry[0]
    if kind == "hf":
        _, repo, path, _ = entry
        folder = path.rsplit("/", 1)[0] if "/" in path else ""
        url = HF.format(repo=repo) + (f"&path={folder}" if folder else "")
        files = get_json(url)
        f = next(x for x in files if x["path"] == path and x.get("lfs"))
        return f"https://huggingface.co/{repo}/resolve/main/{path}", f["lfs"]["oid"], f["size"]
    _, mid, fname, _ = entry
    model = get_json(CIVITAI.format(mid=mid))
    for version in model["modelVersions"]:
        for f in version["files"]:
            if f["name"] == fname and f["type"] == "Model":
                return f["downloadUrl"], f["hashes"]["SHA256"].lower(), f["sizeKB"] * 1024
    raise RuntimeError(f"civitai {mid}: file {fname} not found")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(entry):
    kind, _, fname, dest_name = entry
    dest = DEST / dest_name
    if dest.exists():
        if sha256(dest) == resolve(entry)[1]:
            print(f"ok      {dest_name}", flush=True)
            return
        dest.unlink()
    url, want_sha, size = resolve(entry)
    part = dest.with_suffix(dest.suffix + ".partial")
    src = url.split("/resolve/")[0].split(".com/")[-1] if kind == "hf" else "civitai:%s" % entry[1]
    print("fetch   %s (%.1f GB) <- %s" % (dest_name, size / 2**30, src), flush=True)
    cmd = ["curl", "-fL", "-A", UA, "--retry", "5", "--retry-delay", "5", "-C", "-", "-o", str(part)]
    if "civitai.com" in url:
        cmd += ["-H", "Authorization: Bearer " + TOKEN] if TOKEN else []
    subprocess.run(cmd + [url], check=True)
    if sha256(part) != want_sha:
        raise RuntimeError(f"SHA-256 mismatch for {dest_name}")
    part.rename(dest)
    print(f"done    {dest_name}", flush=True)


if __name__ == "__main__":
    global DEST
    DEST = Path(sys.argv[1] if len(sys.argv) > 1 else "/mnt/storage/AI/comfyui/models")
    DEST.mkdir(parents=True, exist_ok=True)
    failed = []
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        futs = {pool.submit(fetch, e): e for e in MANIFEST}
        for fut in concurrent.futures.as_completed(futs):
            e = futs[fut]
            try:
                fut.result()
            except Exception as ex:
                failed.append(e[3])
                print("FAILED  %s: %s" % (e[3], ex), flush=True)
    if failed:
        raise SystemExit("%d file(s) failed: %s" % (len(failed), ", ".join(sorted(failed))))
    print("all %d files present and verified in %s" % (len(MANIFEST), DEST), flush=True)
