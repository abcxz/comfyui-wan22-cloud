# comfyui-wan22-cloud

Zero-dependency ComfyUI custom node for **Wan 2.2 T2V-A14B (4-step Lightning, 2x GPU upscaled to 1664x960 HD)** in the cloud via [Matchy Studio](https://studio.matchylabs.xyz/studio?src=github), plus a local Wan 2.2 720p workflow JSON for GPU owners.

## Why?
- **Works with zero API key:** Leave `MATCHY_API_KEY` unset on first run to generate **1 free 2-second HD preview** directly inside ComfyUI.
- **No VRAM? No problem:** Run Wan 2.2 (`1664x960 HD`, 5 seconds) at **$0.08 to $0.10 per clip** (50 clips for **$5**, 100 for **$10**, 250 for **$20**; credits never expire, no subscription).
- **Safe credentials & downloads:**
  - Reads `MATCHY_API_KEY` from your environment so API keys are never saved into exported ComfyUI workflow JSONs.
  - API requests only go over HTTPS to `https://studio.matchylabs.xyz` (no workflow-editable `base_url` widget). Operators running a self-hosted gateway may set `MATCHY_BASE_URL` in the server environment (HTTPS required).
  - Downloads use an HTTPS-only `OpenerDirector` (no `urlretrieve`, `file://`, `http://`, or `ftp://` handlers), validate the service host and every redirect, validate `job_id` as a plain filename stem (`^[A-Za-z0-9_-]{1,128}$`), and write atomically inside ComfyUI's output directory (`folder_paths.get_output_directory()`).
- **HD finish built in:** Optional realism LoRA (`natural_look: True`), Matchy Enhance finishing (`remove_ai_look: True`), and 2x GPU upscaling (`hd_upscale: True`).
- **Zero Dependencies:** Python stdlib only (`urllib`, `json`, `os`, `re`, `tempfile`, `time`). Loads cleanly in any fresh ComfyUI install.

## Install
```bash
cd ComfyUI/custom_nodes
git clone https://github.com/abcxz/comfyui-wan22-cloud.git
```

Run once with no key for 1 free 2s HD preview. For full 5s HD clips, get a key at [studio.matchylabs.xyz/studio](https://studio.matchylabs.xyz/studio?src=github) and set:
```bash
export MATCHY_API_KEY="ohf_live_..."
```

On Windows (PowerShell):
```powershell
setx MATCHY_API_KEY "ohf_live_..."
```

Leave the node's optional `api_key` input blank; the node reads `MATCHY_API_KEY` automatically.

## Tests
```bash
python3 -m unittest discover -s tests -v
```

## Included Local Workflow & Links
- [`workflows/wan22_local_i2v_720p.json`](workflows/wan22_local_i2v_720p.json): 4-step FP8 Wan 2.2 local workflow for 24GB+ GPUs.
- [Batch Cost & Keeper-Rate Calculator](https://studio.matchylabs.xyz/wan-2-2-cost?src=github)
- [HTTP API Docs & OpenAPI 3.1](https://studio.matchylabs.xyz/wan-2-2-api)
- [Hugging Face Space (Live Free 2s HD Preview)](https://huggingface.co/spaces/danmdan/wan-2-2-studio)
- [Enhance (GPU Upscaler & AI Realism)](https://studio.matchylabs.xyz/enhance?src=github)
