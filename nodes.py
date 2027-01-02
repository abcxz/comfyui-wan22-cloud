"""Zero-dependency ComfyUI custom node for Matchy Studio Wan 2.2 Cloud."""
import json
import os
import re
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

OFFICIAL_HOST = "studio.matchylabs.xyz"
DEFAULT_BASE_URL = f"https://{OFFICIAL_HOST}"
STUDIO_URL = f"{DEFAULT_BASE_URL}/studio?src=comfyui"
JOB_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
MAX_DOWNLOAD_BYTES = 150 * 1024 * 1024
CHUNK_SIZE = 65536


def _resolve_base_url():
    """Return (normalized_root, hostname, port) for the API base URL.

    Uses the official Matchy Studio host unless the operator sets MATCHY_BASE_URL
    in the server environment. Always requires HTTPS without userinfo or query data.
    """
    raw = os.environ.get("MATCHY_BASE_URL", "").strip() or DEFAULT_BASE_URL
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme != "https":
        raise ValueError("MATCHY_BASE_URL must use https://")
    if not parsed.hostname:
        raise ValueError("MATCHY_BASE_URL must include a valid hostname")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("MATCHY_BASE_URL must not contain credentials")
    if parsed.params or parsed.query or parsed.fragment or ";" in parsed.netloc:
        raise ValueError("MATCHY_BASE_URL must not contain params, query, or fragment")
    port = parsed.port
    path = parsed.path.rstrip("/")
    root = urllib.parse.urlunparse(("https", parsed.netloc, path, "", "", ""))
    return root, parsed.hostname.lower(), port


def _is_allowed_download_host(host, port, base_host, base_port):
    if not host:
        return False
    norm_host = host.lower()
    if any(not label for label in norm_host.split(".")):
        return False
    if base_host == OFFICIAL_HOST and base_port in (None, 443):
        if port not in (None, 443):
            return False
        return norm_host == OFFICIAL_HOST or norm_host.endswith(".matchylabs.xyz")
    return norm_host == base_host and port == base_port


def _validate_download_url(raw_url, root, base_host, base_port):
    if not isinstance(raw_url, str):
        raise ValueError("output_url must be a string")
    candidate = raw_url.strip()
    if not candidate or candidate.startswith("//"):
        raise ValueError("output_url must be an absolute https:// URL or root-relative path")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in candidate):
        raise ValueError("output_url contains invalid control characters")
    if candidate.startswith("/"):
        candidate = urllib.parse.urljoin(root + "/", candidate)
    parsed = urllib.parse.urlparse(candidate)
    if parsed.scheme != "https":
        raise ValueError("Download URL must use https://")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Download URL must not contain credentials")
    if not parsed.hostname:
        raise ValueError("Download URL must include a hostname")
    if not _is_allowed_download_host(parsed.hostname, parsed.port, base_host, base_port):
        raise ValueError(f"Download host is not allowed: {parsed.hostname}")
    return candidate


def _validate_https_image_url(raw_url):
    candidate = raw_url.strip()
    parsed = urllib.parse.urlparse(candidate)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("image_url must use https:// with a valid hostname")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("image_url must not contain credentials")
    return candidate


def _validate_job_id(job_id):
    if not isinstance(job_id, str) or not JOB_ID_RE.fullmatch(job_id):
        raise ValueError("Matchy Studio returned an invalid job_id")
    return job_id


def _get_output_dir():
    try:
        import folder_paths  # type: ignore

        out_dir = folder_paths.get_output_directory()
    except ImportError:
        out_dir = os.path.join(os.getcwd(), "output")
    os.makedirs(out_dir, exist_ok=True)
    return os.path.realpath(out_dir)


def _safe_output_path(out_dir, job_id):
    safe_id = _validate_job_id(job_id)
    real_out_dir = os.path.realpath(out_dir)
    filename = f"{safe_id}.mp4"
    if os.path.basename(filename) != filename:
        raise ValueError("Invalid output filename")
    raw_target = os.path.join(real_out_dir, filename)
    if os.path.islink(raw_target):
        raise ValueError("Refusing to write output through a symlink")
    resolved = os.path.realpath(raw_target)
    if os.path.commonpath([real_out_dir, resolved]) != real_out_dir:
        raise ValueError("Output path escapes the ComfyUI output directory")
    if os.path.dirname(resolved) != real_out_dir:
        raise ValueError("Output path must reside directly inside the ComfyUI output directory")
    return resolved


class _SafeHTTPSRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, root, base_host, base_port):
        super().__init__()
        self._root = root
        self._base_host = base_host
        self._base_port = base_port

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not isinstance(newurl, str) or not newurl.strip() or newurl.startswith("//"):
            raise ValueError("Unsafe redirect location")
        target = newurl.strip()
        if target.startswith("/"):
            parsed_req = urllib.parse.urlparse(req.full_url)
            req_origin = urllib.parse.urlunparse((parsed_req.scheme, parsed_req.netloc, "", "", "", ""))
            target = urllib.parse.urljoin(req_origin + "/", target)
        validated = _validate_download_url(target, self._root, self._base_host, self._base_port)
        redirected = super().redirect_request(req, fp, code, msg, headers, validated)
        if redirected is not None:
            for hdr_dict in (redirected.headers, redirected.unredirected_hdrs):
                for key in list(hdr_dict.keys()):
                    if key.lower() == "authorization":
                        del hdr_dict[key]
        return redirected


def _build_https_opener(root, base_host, base_port):
    """Build an HTTPS-only OpenerDirector without FileHandler, HTTPHandler, or FTPHandler."""
    opener = urllib.request.OpenerDirector()
    opener.add_handler(urllib.request.UnknownHandler())
    opener.add_handler(urllib.request.HTTPSHandler())
    opener.add_handler(urllib.request.HTTPDefaultErrorHandler())
    opener.add_handler(urllib.request.HTTPErrorProcessor())
    opener.add_handler(_SafeHTTPSRedirectHandler(root, base_host, base_port))
    return opener


def _download_to_output(opener, download_url, out_dir, job_id):
    out_path = _safe_output_path(out_dir, job_id)
    req = urllib.request.Request(download_url, method="GET")
    tmp_path = None
    try:
        with opener.open(req, timeout=120) as resp:
            content_length = resp.headers.get("Content-Length") if resp.headers else None
            if content_length is not None:
                try:
                    expected = int(content_length)
                except ValueError:
                    expected = 0
                if expected > MAX_DOWNLOAD_BYTES:
                    raise ValueError(f"Output exceeds {MAX_DOWNLOAD_BYTES} byte safety limit")
            with tempfile.NamedTemporaryFile(
                dir=out_dir,
                prefix=f".{job_id}-",
                suffix=".tmp",
                delete=False,
            ) as tmp_file:
                tmp_path = tmp_file.name
                total = 0
                while True:
                    chunk = resp.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_DOWNLOAD_BYTES:
                        raise ValueError(f"Output exceeds {MAX_DOWNLOAD_BYTES} byte safety limit")
                    tmp_file.write(chunk)
        # Re-check target immediately before replacing to guard against symlink swaps.
        final_path = _safe_output_path(out_dir, job_id)
        os.replace(tmp_path, final_path)
        tmp_path = None
        return final_path
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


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
            },
            "optional": {
                "api_key": (
                    "STRING",
                    {
                        "default": "",
                        "tooltip": "Leave blank to run 1 free 2s HD preview, or set MATCHY_API_KEY env var for full 5s HD clips.",
                    },
                ),
                "image_url": ("STRING", {"default": ""}),
                "remove_ai_look": (
                    "BOOLEAN",
                    {
                        "default": True,
                        "tooltip": "Apply Matchy Enhance camera realism finishing at no extra credit cost.",
                    },
                ),
                "hd_upscale": (
                    "BOOLEAN",
                    {
                        "default": True,
                        "tooltip": "2x GPU upscale Wan 2.2 outputs to 1664x960 HD at no extra credit cost.",
                    },
                ),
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
        api_key="",
        image_url="",
        remove_ai_look=True,
        hd_upscale=True,
    ):
        root, base_host, base_port = _resolve_base_url()
        token = os.environ.get("MATCHY_API_KEY", "").strip() or (api_key or "").strip()
        use_trial = False
        if not token:
            if model != "wan-2.2-t2v":
                raise RuntimeError(
                    "Missing MATCHY_API_KEY environment variable for this model. "
                    f"Select wan-2.2-t2v to run 1 free 2s HD preview, or get 50 clips for $5 at {STUDIO_URL}"
                )
            use_trial = True
            print(
                f"[Matchy Studio] No MATCHY_API_KEY set. Running 1 free 2s HD preview. "
                f"Get 50 full 5s HD clips for $5 at {STUDIO_URL}",
                flush=True,
            )

        payload = {
            "model": model,
            "prompt": (prompt or "").strip(),
            "duration": 2 if use_trial else int(duration),
            "source": "comfyui-wan22-cloud" if use_trial else "comfyui",
        }
        if use_trial:
            payload["trial"] = True
        if model == "wan-2.2-t2v":
            settings = {}
            if natural_look:
                settings["lora"] = "phone"
            if remove_ai_look:
                settings["refine"] = True
            if hd_upscale:
                settings["upscale"] = True
            if settings:
                payload["settings"] = settings
        if (image_url or "").strip():
            payload["image_url"] = _validate_https_image_url(image_url)

        opener = _build_https_opener(root, base_host, base_port)
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"

        req = urllib.request.Request(
            f"{root}/v1/generate",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with opener.open(req, timeout=30) as resp:
                created = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            try:
                msg = json.loads(detail).get("error", detail)
            except Exception:
                msg = detail
            if exc.code == 402:
                raise RuntimeError(f"{msg} Get 50 full 5s HD clips for $5 at {STUDIO_URL}") from exc
            raise RuntimeError(f"Matchy Studio returned HTTP {exc.code}: {msg}") from exc

        job_id = _validate_job_id(created.get("job_id"))

        for _ in range(180):
            with opener.open(f"{root}/v1/jobs/{job_id}", timeout=20) as poll:
                data = json.loads(poll.read().decode("utf-8"))
            status = data.get("status")
            if status == "completed":
                out_url = data.get("output_url") or ""
                if not out_url:
                    raise RuntimeError(f"Job {job_id} completed without an output_url.")
                download_url = _validate_download_url(out_url, root, base_host, base_port)
                out_dir = _get_output_dir()
                out_path = _download_to_output(opener, download_url, out_dir, job_id)
                return (out_path,)
            if status == "failed":
                raise RuntimeError(data.get("error", f"Cloud generation failed (job {job_id})"))
            time.sleep(3.0)
        raise TimeoutError(f"Timed out waiting for job {job_id}")


NODE_CLASS_MAPPINGS = {"Wan22CloudGenerate": Wan22CloudGenerateNode}
NODE_DISPLAY_NAME_MAPPINGS = {"Wan22CloudGenerate": "Wan 2.2 Cloud Generate (Matchy Labs)"}
