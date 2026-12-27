# comfyui-wan22-cloud

Zero-dependency ComfyUI custom node for **Wan 2.2 T2V-A14B (4-step Lightning)** on Modal A100 via [Matchy Studio](https://studio.matchylabs.xyz/studio?src=github) — plus a local Wan 2.2 720p workflow JSON for GPU owners.

## Why?
- **No VRAM? No problem:** Run Wan 2.2 (`832×480`, 5 seconds, ~55s warm) at **$0.08–$0.10 per clip** (50 clips for **$5**, 100 for **$10**, 250 for **$20** — credits never expire, no subscription).
- **Try 1 free 2s preview first:** [studio.matchylabs.xyz/studio](https://studio.matchylabs.xyz/studio?src=github) or right inside our [free Hugging Face Space](https://huggingface.co/spaces/danmdan/wan-2-2-studio).
- **Safe credentials & downloads:**
  - Reads `MATCHY_API_KEY` from your environment so API keys are never saved into exported ComfyUI workflow JSONs.
  - API requests only go over HTTPS to `https://studio.matchylabs.xyz` (no workflow-editable `base_url` widget). Operators running a self-hosted gateway may set `MATCHY_BASE_URL` in the server environment (HTTPS required).
  - Downloads use an HTTPS-only `OpenerDirector` (no `urlretrieve`, `file://`, `http://`, or `ftp://` handlers), validate the service host and every redirect, validate `job_id` as a plain filename stem (`^[A-Za-z0-9_-]{1,128}$`), and write atomically inside ComfyUI's output directory (`folder_paths.get_output_directory()`).
- **Natural camera look built in:** Optional detail-stage realism LoRA (`natural_look: True`).
- **Zero Dependencies:** Python stdlib only (`urllib`, `json`, `os`, `re`, `tempfile`, `time`). Loads cleanly in any fresh ComfyUI install.

## Install
```bash
cd ComfyUI/custom_nodes
git clone https://github.com/abcxz/comfyui-wan22-cloud.git
export MATCHY_API_KEY="ohf_live_..."
```

On Windows (PowerShell):
```powershell
setx MATCHY_API_KEY "ohf_live_..."
```

Leave the node's optional `api_key` input blank — the node reads `MATCHY_API_KEY` automatically.

## Tests
```bash
python3 -m unittest discover -s tests -v
```

## Included Local Workflow & Links
- [`workflows/wan22_local_i2v_720p.json`](workflows/wan22_local_i2v_720p.json) — 4-step FP8 Wan 2.2 local workflow for 24GB+ GPUs.
- [Batch Cost & Keeper-Rate Calculator](https://studio.matchylabs.xyz/wan-2-2-cost?src=github)
- [HTTP API Docs & OpenAPI 3.1](https://studio.matchylabs.xyz/wan-2-2-api)
- [Hugging Face Space (Live Free 2s Preview)](https://huggingface.co/spaces/danmdan/wan-2-2-studio)
- [Enhance (Remove AI Plastic Look)](https://studio.matchylabs.xyz/enhance?src=github)
