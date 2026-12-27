import json
import os
import time
import urllib.request


class Wan22CloudGenerateNode:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "prompt": ("STRING", {"multiline": True, "default": "Cinematic tracking shot, 35mm film"}),
                "model": (["wan-2.2-i2v", "wan-2.2-ti2v-5b", "ltx-2.5-av", "muse-video-2"],),
                "duration": ("INT", {"default": 5, "min": 4, "max": 30}),
                "api_key": ("STRING", {"default": ""}),
                "base_url": ("STRING", {"default": "http://localhost:3000"}),
            },
            "optional": {
                "image_url": ("STRING", {"default": ""}),
            },
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("mp4_path",)
    FUNCTION = "generate"
    CATEGORY = "video/cloud"

    def generate(self, prompt, model, duration, api_key, base_url, image_url=""):
        root = base_url.rstrip("/")
        payload = {"model": model, "prompt": prompt, "duration": duration, "source": "comfyui-node"}
        if image_url.strip():
            payload["image_url"] = image_url.strip()
        headers = {"Content-Type": "application/json"}
        if api_key.strip():
            headers["Authorization"] = f"Bearer {api_key.strip()}"

        req = urllib.request.Request(f"{root}/v1/generate", data=json.dumps(payload).encode(), headers=headers)
        with urllib.request.urlopen(req, timeout=30) as resp:
            job_id = json.loads(resp.read().decode())["job_id"]

        for _ in range(180):
            with urllib.request.urlopen(f"{root}/v1/jobs/{job_id}", timeout=15) as poll:
                data = json.loads(poll.read().decode())
            if data.get("status") == "completed":
                out_url = data["output_url"]
                if out_url.startswith("/"):
                    out_url = f"{root}{out_url}"
                out_dir = os.path.join(os.getcwd(), "output")
                os.makedirs(out_dir, exist_ok=True)
                out_path = os.path.join(out_dir, f"{job_id}.mp4")
                urllib.request.urlretrieve(out_url, out_path)
                return (out_path,)
            if data.get("status") == "failed":
                raise RuntimeError(data.get("error", "Cloud generation failed"))
            time.sleep(1.5)
        raise TimeoutError(f"Timed out waiting for job {job_id}")


NODE_CLASS_MAPPINGS = {"Wan22CloudGenerate": Wan22CloudGenerateNode}
NODE_DISPLAY_NAME_MAPPINGS = {"Wan22CloudGenerate": "Wan 2.2 / LTX-2.5 Cloud Generate"}
