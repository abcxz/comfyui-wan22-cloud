"""Zero-dependency ComfyUI custom node for Matchy Studio Wan 2.2 Cloud."""
import json
import os
import time
import urllib.error
import urllib.request

DEFAULT_BASE_URL = "https://studio.matchylabs.xyz"
STUDIO_URL = "https://studio.matchylabs.xyz/studio?src=comfyui"


class Wan22CloudGenerateNode:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "prompt": (
                    "STRING",
                    {
                        "multiline": True,
                        "default": "A barista pours steamed milk into a ceramic cup in morning light",
                    },
                ),
                "model": (
                    ["wan-2.2-t2v", "wan-2.2-i2v", "wan-2.2-ti2v-5b", "ltx-2.5-av", "muse-video-2"],
                    {"default": "wan-2.2-t2v"},
                ),
                "duration": ("INT", {"default": 5, "min": 4, "max": 30}),
                "natural_look": ("BOOLEAN", {"default": True}),
                "base_url": ("STRING", {"default": DEFAULT_BASE_URL}),
            },
            "optional": {
                "api_key": (
                    "STRING",
                    {
                        "default": "",
                        "tooltip": "Leave blank and set MATCHY_API_KEY env var so credentials are never saved in workflow JSONs.",
                    },
                ),
                "image_url": ("STRING", {"default": ""}),
            },
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("mp4_path",)
    FUNCTION = "generate"
    CATEGORY = "video/cloud"

    def generate(
        self,
        prompt,
        model="wan-2.2-t2v",
        duration=5,
        natural_look=True,
        base_url=DEFAULT_BASE_URL,
        api_key="",
        image_url="",
    ):
        root = (base_url or DEFAULT_BASE_URL).rstrip("/")
        token = os.environ.get("MATCHY_API_KEY", "").strip() or (api_key or "").strip()
        if not token:
            raise RuntimeError(
                "Missing MATCHY_API_KEY environment variable (preferred so keys stay out of workflow JSONs). "
                f"Get 50 clips for $5 or try 1 free 2s preview at {STUDIO_URL}"
            )

        payload = {
            "model": model,
            "prompt": (prompt or "").strip(),
            "duration": int(duration),
            "source": "comfyui",
        }
        if model == "wan-2.2-t2v" and natural_look:
            payload["settings"] = {"lora": "phone"}
        if (image_url or "").strip():
            payload["image_url"] = image_url.strip()

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        }

        req = urllib.request.Request(
            f"{root}/v1/generate",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                created = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            try:
                msg = json.loads(detail).get("error", detail)
            except Exception:
                msg = detail
            if exc.code == 402:
                raise RuntimeError(f"{msg} — top up at {STUDIO_URL}") from exc
            raise RuntimeError(f"Matchy Studio returned HTTP {exc.code}: {msg}") from exc

        job_id = created.get("job_id")
        if not job_id:
            raise RuntimeError("Matchy Studio did not return a job_id.")

        for _ in range(180):
            with urllib.request.urlopen(f"{root}/v1/jobs/{job_id}", timeout=20) as poll:
                data = json.loads(poll.read().decode("utf-8"))
            status = data.get("status")
            if status == "completed":
                out_url = data.get("output_url") or ""
                if not out_url:
                    raise RuntimeError(f"Job {job_id} completed without an output_url.")
                if out_url.startswith("/"):
                    out_url = f"{root}{out_url}"
                out_dir = os.path.join(os.getcwd(), "output")
                os.makedirs(out_dir, exist_ok=True)
                out_path = os.path.join(out_dir, f"{job_id}.mp4")
                urllib.request.urlretrieve(out_url, out_path)
                return (out_path,)
            if status == "failed":
                raise RuntimeError(data.get("error", f"Cloud generation failed (job {job_id})"))
            time.sleep(3.0)
        raise TimeoutError(f"Timed out waiting for job {job_id}")


NODE_CLASS_MAPPINGS = {"Wan22CloudGenerate": Wan22CloudGenerateNode}
NODE_DISPLAY_NAME_MAPPINGS = {"Wan22CloudGenerate": "Wan 2.2 Cloud Generate (Matchy Labs)"}
