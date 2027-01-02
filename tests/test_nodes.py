import io
import json
import os
import sys
import tempfile
import types
import unittest
import urllib.error
import urllib.request
from unittest import mock

import nodes


class _FakeResponse:
    def __init__(self, body: bytes, headers=None):
        self._stream = io.BytesIO(body)
        self.headers = headers or {}

    def read(self, n=-1):
        return self._stream.read(n)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class Wan22CloudNodeSecurityTests(unittest.TestCase):
    def test_base_url_removed_from_input_types(self):
        inputs = nodes.Wan22CloudGenerateNode.INPUT_TYPES()
        self.assertNotIn("base_url", inputs.get("required", {}))
        self.assertNotIn("base_url", inputs.get("optional", {}))

    def test_resolve_base_url_default_and_operator_env(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            root, host, port = nodes._resolve_base_url()
        self.assertEqual((root, host, port), ("https://studio.matchylabs.xyz", "studio.matchylabs.xyz", None))

        with mock.patch.dict(os.environ, {"MATCHY_BASE_URL": "https://gateway.example.com:8443/api/"}, clear=True):
            root, host, port = nodes._resolve_base_url()
        self.assertEqual((root, host, port), ("https://gateway.example.com:8443/api", "gateway.example.com", 8443))

    def test_resolve_base_url_rejects_invalid_values(self):
        bad_values = [
            "http://studio.matchylabs.xyz",
            "file:///etc/passwd",
            "ftp://studio.matchylabs.xyz",
            "https://user:pass@studio.matchylabs.xyz",
            "https://studio.matchylabs.xyz?foo=bar",
            "https://studio.matchylabs.xyz#frag",
            "https://studio.matchylabs.xyz;param=1",
            "https://",
        ]
        for bad in bad_values:
            with self.subTest(bad=bad):
                with mock.patch.dict(os.environ, {"MATCHY_BASE_URL": bad}, clear=True):
                    with self.assertRaises(ValueError):
                        nodes._resolve_base_url()

    def test_validate_download_url_rejects_disallowed_schemes_and_hosts(self):
        root, base_host, base_port = ("https://studio.matchylabs.xyz", "studio.matchylabs.xyz", None)
        bad_urls = [
            "",
            "file:///etc/passwd",
            "http://studio.matchylabs.xyz/a.mp4",
            "https://evil.example/a.mp4",
            "//evil.example/a.mp4",
            "https://user:pass@studio.matchylabs.xyz/a.mp4",
            "https://studio.matchylabs.xyz.evil.com/a.mp4",
            "https://studio.matchylabs.xyz:8443/a.mp4",
            "https://.matchylabs.xyz/a.mp4",
        ]
        for bad in bad_urls:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    nodes._validate_download_url(bad, root, base_host, base_port)

        self.assertEqual(
            nodes._validate_download_url("/api/v1/jobs/job_1/file?exp=1&sig=abc", root, base_host, base_port),
            "https://studio.matchylabs.xyz/api/v1/jobs/job_1/file?exp=1&sig=abc",
        )
        self.assertEqual(
            nodes._validate_download_url("https://media.matchylabs.xyz/clip.mp4", root, base_host, base_port),
            "https://media.matchylabs.xyz/clip.mp4",
        )

    def test_validate_download_url_strict_for_custom_operator_base_url(self):
        root, base_host, base_port = ("https://custom.internal:8443", "custom.internal", 8443)
        self.assertEqual(
            nodes._validate_download_url("/clip.mp4", root, base_host, base_port),
            "https://custom.internal:8443/clip.mp4",
        )
        with self.assertRaises(ValueError):
            nodes._validate_download_url("https://studio.matchylabs.xyz/clip.mp4", root, base_host, base_port)
        with self.assertRaises(ValueError):
            nodes._validate_download_url("https://custom.internal/clip.mp4", root, base_host, base_port)

    def test_https_opener_excludes_file_http_ftp_handlers(self):
        opener = nodes._build_https_opener("https://studio.matchylabs.xyz", "studio.matchylabs.xyz", None)
        for url in ("file:///etc/passwd", "http://studio.matchylabs.xyz/a.mp4", "ftp://studio.matchylabs.xyz/a.mp4"):
            with self.subTest(url=url):
                with self.assertRaises(urllib.error.URLError):
                    opener.open(url)

    def test_redirect_handler_blocks_unsafe_targets_and_strips_auth(self):
        handler = nodes._SafeHTTPSRedirectHandler("https://studio.matchylabs.xyz", "studio.matchylabs.xyz", None)
        req = urllib.request.Request(
            "https://studio.matchylabs.xyz/v1/jobs/job_1",
            headers={"Authorization": "Bearer secret"},
        )
        for bad in (
            "https://evil.example/a.mp4",
            "http://studio.matchylabs.xyz/a.mp4",
            "file:///etc/passwd",
            "//evil.example/a.mp4",
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    handler.redirect_request(req, None, 302, "Found", {}, bad)

        redirected = handler.redirect_request(
            req,
            None,
            302,
            "Found",
            {},
            "/api/v1/jobs/job_1/file?exp=1&sig=abc",
        )
        self.assertIsNotNone(redirected)
        self.assertEqual(redirected.full_url, "https://studio.matchylabs.xyz/api/v1/jobs/job_1/file?exp=1&sig=abc")
        self.assertNotIn("Authorization", redirected.headers)
        self.assertNotIn("Authorization", redirected.unredirected_hdrs)

    def test_validate_job_id_rejects_traversal_and_bad_chars(self):
        bad_ids = [
            "",
            "../escape",
            "foo/bar",
            r"foo\bar",
            ".hidden",
            "..",
            "a.mp4",
            "a" * 129,
            None,
        ]
        for bad in bad_ids:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    nodes._validate_job_id(bad)

        self.assertEqual(nodes._validate_job_id("job_8b4a8437512d19b5adac"), "job_8b4a8437512d19b5adac")
        self.assertEqual(nodes._validate_job_id("A" * 128), "A" * 128)

    def test_get_output_dir_uses_folder_paths_and_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_mod = types.SimpleNamespace(get_output_directory=lambda: os.path.join(tmp, "comfy_out"))
            with mock.patch.dict(sys.modules, {"folder_paths": fake_mod}):
                self.assertEqual(nodes._get_output_dir(), os.path.realpath(os.path.join(tmp, "comfy_out")))

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(sys.modules, {"folder_paths": None}):
                with mock.patch("os.getcwd", return_value=tmp):
                    self.assertEqual(nodes._get_output_dir(), os.path.realpath(os.path.join(tmp, "output")))

    def test_safe_output_path_rejects_symlink_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = os.path.join(tmp, "out")
            outside = os.path.join(tmp, "outside.mp4")
            os.makedirs(out_dir)
            with open(outside, "wb") as f:
                f.write(b"orig")
            os.symlink(outside, os.path.join(out_dir, "job_sym.mp4"))
            with self.assertRaises(ValueError):
                nodes._safe_output_path(out_dir, "job_sym")

    def test_download_enforces_size_limit_and_cleans_temp_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            class _OversizedOpener:
                def open(self, req, timeout=120):
                    return _FakeResponse(b"x" * 20)

            with mock.patch.object(nodes, "MAX_DOWNLOAD_BYTES", 10):
                with self.assertRaises(ValueError):
                    nodes._download_to_output(
                        _OversizedOpener(),
                        "https://studio.matchylabs.xyz/api/v1/jobs/job_big/file?exp=1&sig=abc",
                        tmp,
                        "job_big",
                    )
            self.assertEqual(os.listdir(tmp), [])

    def test_generate_happy_path_relative_and_absolute_output_urls(self):
        for label, out_url in (
            ("relative", "/api/v1/jobs/job_123/file?exp=1&sig=abc"),
            ("absolute", "https://studio.matchylabs.xyz/api/v1/jobs/job_123/file?exp=1&sig=abc"),
        ):
            with self.subTest(label=label):
                with tempfile.TemporaryDirectory() as tmp:
                    out_dir = os.path.join(tmp, "comfy_out")
                    fake_mod = types.SimpleNamespace(get_output_directory=lambda: out_dir)
                    seen_urls = []

                    class _FakeOpener:
                        def open(self, req, timeout=30):
                            url = req.full_url if isinstance(req, urllib.request.Request) else req
                            seen_urls.append(url)
                            if url.endswith("/v1/generate"):
                                return _FakeResponse(json.dumps({"job_id": "job_123"}).encode("utf-8"))
                            if url.endswith("/v1/jobs/job_123"):
                                return _FakeResponse(
                                    json.dumps({"status": "completed", "output_url": out_url}).encode("utf-8")
                                )
                            if url == "https://studio.matchylabs.xyz/api/v1/jobs/job_123/file?exp=1&sig=abc":
                                return _FakeResponse(b"fake-mp4-bytes", {"Content-Length": "14"})
                            raise AssertionError(f"Unexpected URL: {url}")

                    with mock.patch.dict(os.environ, {"MATCHY_API_KEY": "ohf_live_test"}, clear=True):
                        with mock.patch.dict(sys.modules, {"folder_paths": fake_mod}):
                            with mock.patch.object(nodes, "_build_https_opener", return_value=_FakeOpener()):
                                (saved_path,) = nodes.Wan22CloudGenerateNode().generate(
                                    prompt="A barista pours milk",
                                    model="wan-2.2-t2v",
                                    duration=5,
                                    natural_look=True,
                                )
                    expected_path = os.path.join(os.path.realpath(out_dir), "job_123.mp4")
                    self.assertEqual(saved_path, expected_path)
                    with open(saved_path, "rb") as f:
                        self.assertEqual(f.read(), b"fake-mp4-bytes")
                    self.assertEqual(len(seen_urls), 3)

    def test_zero_key_trial_forwards_hd_settings_and_handles_402(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = os.path.join(tmp, "comfy_out")
            fake_mod = types.SimpleNamespace(get_output_directory=lambda: out_dir)
            seen = {}

            class _TrialOpener:
                def open(self, req, timeout=30):
                    url = req.full_url if isinstance(req, urllib.request.Request) else req
                    if url.endswith("/v1/generate"):
                        seen["headers"] = {k.lower(): v for k, v in req.headers.items()}
                        seen["payload"] = json.loads(req.data.decode("utf-8"))
                        return _FakeResponse(json.dumps({"job_id": "job_trial1"}).encode("utf-8"))
                    if url.endswith("/v1/jobs/job_trial1"):
                        return _FakeResponse(
                            json.dumps({"status": "completed", "output_url": "/api/v1/jobs/job_trial1/file?exp=1&sig=abc"}).encode("utf-8")
                        )
                    return _FakeResponse(b"hd-trial", {"Content-Length": "8"})

            with mock.patch.dict(os.environ, {}, clear=True):
                with mock.patch.dict(sys.modules, {"folder_paths": fake_mod}):
                    with mock.patch.object(nodes, "_build_https_opener", return_value=_TrialOpener()):
                        (saved_path,) = nodes.Wan22CloudGenerateNode().generate(
                            prompt="A neon Tokyo street",
                            model="wan-2.2-t2v",
                            duration=5,
                            natural_look=True,
                            remove_ai_look=True,
                            hd_upscale=True,
                        )
            self.assertNotIn("authorization", seen["headers"])
            self.assertEqual(seen["payload"]["trial"], True)
            self.assertEqual(seen["payload"]["duration"], 2)
            self.assertEqual(seen["payload"]["source"], "comfyui-wan22-cloud")
            self.assertEqual(seen["payload"]["settings"], {"lora": "phone", "refine": True, "upscale": True})
            with open(saved_path, "rb") as f:
                self.assertEqual(f.read(), b"hd-trial")

            class _Err402Opener:
                def open(self, req, timeout=30):
                    raise urllib.error.HTTPError(
                        req.full_url,
                        402,
                        "Payment Required",
                        {},
                        io.BytesIO(json.dumps({"error": "Free preview already used."}).encode("utf-8")),
                    )

            with mock.patch.dict(os.environ, {}, clear=True):
                with mock.patch.object(nodes, "_build_https_opener", return_value=_Err402Opener()):
                    with self.assertRaises(RuntimeError) as ctx:
                        nodes.Wan22CloudGenerateNode().generate(prompt="Test", model="wan-2.2-t2v")
            self.assertIn("studio.matchylabs.xyz/studio", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
