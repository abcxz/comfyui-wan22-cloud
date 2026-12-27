# comfyui-wan22-cloud

Zero-dependency ComfyUI custom node for **Wan 2.2 (I2V-A14B / TI2V-5B)**, **LTX-2.5 (Audio+Video)**, and **Meta Muse Video 2** — plus a free local Wan 2.2 720p workflow JSON for GPU owners.

## Why?
- **No VRAM? No problem:** Run Wan 2.2 at **$0.06–$0.08 per 5s clip** (zero content retention, 1-hour auto-expiring R2 URLs).
- **2 Free Clips (No Login):** Leave `api_key` blank to test 2 free clips, or grab a **$10 / 100-clip non-expiring API key** in `/studio`.
- **Zero Dependencies:** Uses Python stdlib only (`urllib`, `json`, `os`, `time`). Loads cleanly in any fresh ComfyUI install.

## Install
```bash
cd ComfyUI/custom_nodes
git clone https://github.com/<your-org>/comfyui-wan22-cloud.git
```

## Included Local Workflow
- [`workflows/wan22_local_i2v_720p.json`](workflows/wan22_local_i2v_720p.json) — 4-step FP8 Wan 2.2 local workflow for 24GB+ GPUs.
