"""Tests of the skill scripts against a local fake of the Safe Creative API v3 (no network).

    python3 -m unittest discover -s tests -v

The fake answers like the contract (https://api.safecreative.org/v3/openapi.yaml) for the calls the scripts make:
GET /me, POST /uploads, PUT /uploads/{upload_id}/content (on the "upload server", without Authorization),
GET /uploads/{upload_id}, POST /works with Idempotency-Key, a 429 with Retry-After and an error body.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "skills", "safecreative-api-skill", "scripts")


class FakeApi(BaseHTTPRequestHandler):
    """A tiny stand-in of the API; the test reads `requests` to see what the scripts sent."""

    state = {}

    def log_message(self, *args):  # quiet
        pass

    def _reply(self, status, body=None, headers=None):
        raw = b"" if body is None else json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Request-Id", "req_test")
        self.send_header("X-SC-Environment", "test")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def _record(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        self.state["requests"].append({"method": self.command, "path": self.path, "headers": dict(self.headers.items()),
                                       "body": body})
        return body

    def _error(self, status, code, retryable=False, headers=None):
        self._reply(status, {"error": {"code": code, "message": code, "retryable": retryable,
                                       "request_id": "req_test"}}, headers)

    def do_GET(self):
        self._record()
        s = self.state
        if self.path == "/v3/me":
            if s.get("rate_limit_once"):
                s["rate_limit_once"] = False
                return self._error(429, "rate_limited", True, {"Retry-After": "1"})
            return self._reply(200, {"environment": "test", "credential": {"type": "api_key", "id": "k1"},
                                     "scopes": ["works:write"], "sections": ["common", "pi"]})
        if self.path == "/v3/quota":
            return self._error(429, "api_quota_exceeded", True, {"Retry-After": "40000"})
        if self.path.startswith("/v3/uploads/upl_"):
            upload_id = self.path.rsplit("/", 1)[1]
            s["polls"] = s.get("polls", 0) + 1
            if s["polls"] < 2:
                return self._reply(200, {"upload_id": upload_id, "state": "processing", "expires_at": "2026-11-18T09:00:00Z"})
            return self._reply(200, {"upload_id": upload_id, "purpose": "work_file", "state": "ready",
                                     "expires_at": "2026-11-18T09:00:00Z", "sha1": s.get("server_sha1") or s.get("sha1"),
                                     "size": s.get("size")})
        if self.path == "/v3/works/2611133345870":
            return self._error(404, "not_found")
        return self._error(404, "not_found")

    def do_POST(self):
        body = self._record()
        if self.path == "/v3/uploads":
            req = json.loads(body)
            self.state["size"] = req["size"]
            port = self.server.server_address[1]
            return self._reply(201, {"upload_id": "upl_Test1", "purpose": req["purpose"], "state": "waiting_content",
                                     "upload_url": f"http://127.0.0.1:{port}/v3/uploads/upl_Test1/content",
                                     "method": "PUT", "max_size": 2097152000, "expires_at": "2026-11-17T10:00:00Z"})
        if self.path == "/v3/works":
            return self._reply(201, {"code": "2611133345870", "title": "Summer song", "state": "registered",
                                     "work_type": {"code": "music", "name": "Music"}, "created_at": "2026-11-17T09:00:00Z"})
        return self._error(404, "not_found")

    def do_PUT(self):
        body = self._record()
        if self.path == "/v3/uploads/upl_Test1/content":
            self.state["sha1"] = hashlib.sha1(body).hexdigest()
            return self._reply(201, {"upload_id": "upl_Test1", "state": "processing", "sha1": self.state["sha1"],
                                     "size": len(body)})
        return self._error(404, "not_found")


class ScriptsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeApi)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}/v3"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        FakeApi.state.clear()
        FakeApi.state["requests"] = []
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def run_script(self, name, *args, key="sc_test_abc", base=True, stdin=None):
        env = {k: v for k, v in os.environ.items() if k not in ("SC_API_KEY", "SC_API_BASE")}
        if key is not None:
            env["SC_API_KEY"] = key
        if base:
            env["SC_API_BASE"] = self.base
        return subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, name), *args], env=env, input=stdin,
                              capture_output=True, text=True, timeout=60)

    def file(self, content=b"hello safe creative\n", name="song.mp3"):
        path = os.path.join(self.tmp.name, name)
        with open(path, "wb") as f:
            f.write(content)
        return path

    # --- sc_hash ----------------------------------------------------------------------------------------------------

    def test_hash_known_vectors(self):
        path = self.file(b"abc", "abc.txt")
        r = self.run_script("sc_hash.py", "--json", "--md5", path)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["sha1"], "a9993e364706816aba3e25717850c26c9cd0d89d")
        self.assertEqual(out["sha256"], "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
        self.assertEqual(out["md5"], "900150983cd24fb0d6963f7d28e17f72")
        self.assertEqual(out["size"], 3)
        self.assertEqual(out["file_name"], "abc.txt")
        r = self.run_script("sc_hash.py", "--alg", "sha1", "-", stdin="abc")
        self.assertEqual(r.stdout.strip(), "a9993e364706816aba3e25717850c26c9cd0d89d")

    # --- sc_api -----------------------------------------------------------------------------------------------------

    def test_hash_evidence_body(self):
        path = self.file(b"abc", "evidence.txt")
        r = self.run_script("sc_hash.py", "--evidence", path)
        self.assertEqual(r.returncode, 0, r.stderr)
        hashes = json.loads(r.stdout)["hashes"]
        self.assertEqual(hashes["file_name"], "evidence.txt")
        self.assertEqual(hashes["size"], 3)
        self.assertEqual(hashes["md5"], "900150983cd24fb0d6963f7d28e17f72")
        self.assertEqual(hashes["sha1"], "a9993e364706816aba3e25717850c26c9cd0d89d")
        self.assertEqual(hashes["sha256"], "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
        self.assertTrue(hashes["sha512"].startswith("ddaf35a193617aba"))

    def test_get_me_sends_the_key(self):
        r = self.run_script("sc_api.py", "get", "/me")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["environment"], "test")
        self.assertIn("HTTP 200 (request req_test) [test]", r.stderr)
        self.assertEqual(FakeApi.state["requests"][0]["headers"]["Authorization"], "Bearer sc_test_abc")

    def test_retries_a_rate_limited_get_after_retry_after(self):
        FakeApi.state["rate_limit_once"] = True
        r = self.run_script("sc_api.py", "get", "/me")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(FakeApi.state["requests"]), 2)
        self.assertIn("retrying in 1.0s", r.stderr)

    def test_does_not_wait_for_the_daily_quota(self):
        r = self.run_script("sc_api.py", "get", "/quota")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(json.loads(r.stdout)["error"]["code"], "api_quota_exceeded")
        self.assertEqual(len(FakeApi.state["requests"]), 1)
        self.assertIn("Retry-After: 40000", r.stderr)

    def test_error_body_and_exit_code(self):
        r = self.run_script("sc_api.py", "get", "/works/2611133345870")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(json.loads(r.stdout)["error"]["code"], "not_found")

    def test_post_with_idempotency_key(self):
        body = json.dumps({"title": "Summer song", "work_type": "music", "license": "copyright",
                           "file": {"upload_id": "upl_Test1"}})
        r = self.run_script("sc_api.py", "post", "/works", "--json", body, "--idempotency-key", "auto")
        self.assertEqual(r.returncode, 0, r.stderr)
        sent = FakeApi.state["requests"][0]
        self.assertEqual(len(sent["headers"]["Idempotency-Key"]), 36)
        self.assertIn(sent["headers"]["Idempotency-Key"], r.stderr)
        self.assertEqual(json.loads(sent["body"])["license"], "copyright")

    def test_live_write_is_refused_without_confirmation(self):
        r = self.run_script("sc_api.py", "post", "/works", "--json", "{}", key="sc_live_abc")
        self.assertEqual(r.returncode, 2)
        self.assertIn("--yes-live", r.stderr)
        self.assertEqual(FakeApi.state["requests"], [])
        r = self.run_script("sc_api.py", "get", "/me", key="sc_live_abc")
        self.assertEqual(r.returncode, 0, "a read with a live key is allowed")
        r = self.run_script("sc_api.py", "post", "/works", "--json", "{}", "--yes-live", key="sc_live_abc")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_dry_run_sends_nothing_and_picks_the_server_by_key(self):
        r = self.run_script("sc_api.py", "post", "/works", "--json", "{}", "--dry-run", base=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        shown = json.loads(r.stdout)
        self.assertEqual(shown["url"], "https://sandbox.safecreative.org/v3/works")
        self.assertNotIn("sc_test_abc", r.stdout, "the credential is redacted")
        r = self.run_script("sc_api.py", "get", "/v3/me", "--dry-run", base=False, key="sc_live_abc")
        self.assertEqual(json.loads(r.stdout)["url"], "https://api.safecreative.org/v3/me")
        self.assertEqual(FakeApi.state["requests"], [])

    # --- sc_upload --------------------------------------------------------------------------------------------------

    def test_upload_in_two_steps_without_authorization_on_the_content(self):
        path = self.file()
        r = self.run_script("sc_upload.py", path, "--interval", "0")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "upl_Test1")
        reqs = FakeApi.state["requests"]
        self.assertEqual([(q["method"], q["path"].split("?")[0]) for q in reqs[:2]],
                         [("POST", "/v3/uploads"), ("PUT", "/v3/uploads/upl_Test1/content")])
        created = json.loads(reqs[0]["body"])
        self.assertEqual(created, {"file_name": "song.mp3", "size": os.path.getsize(path), "content_type": "audio/mpeg",
                                   "purpose": "work_file"})
        self.assertNotIn("Authorization", reqs[1]["headers"], "the upload_url is the credential")
        self.assertEqual(reqs[1]["headers"]["Content-Length"], str(os.path.getsize(path)))
        self.assertTrue(all(q["method"] == "GET" for q in reqs[2:]) and len(reqs) >= 4, "polled until ready")

    def test_upload_detects_a_sha1_mismatch(self):
        FakeApi.state["server_sha1"] = "0" * 40
        r = self.run_script("sc_upload.py", self.file(), "--interval", "0")
        self.assertEqual(r.returncode, 1)
        self.assertIn("sha1", r.stderr)

    def test_upload_with_live_key_needs_confirmation(self):
        r = self.run_script("sc_upload.py", self.file(), key="sc_live_abc")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(FakeApi.state["requests"], [])

    # --- sc_verify_webhook ------------------------------------------------------------------------------------------

    def test_webhook_signature(self):
        sys.path.insert(0, SCRIPTS)
        try:
            import sc_verify_webhook as v
        finally:
            sys.path.pop(0)
        body = b'{"id":"evt_1","type":"webhook.test","created_at":"2026-11-17T09:00:00Z","account":"1606250123456","data":{}}'
        ts = "1794571200"
        sig = v.sign("whsec_test", ts, body)
        self.assertTrue(v.verify("whsec_test", ts, sig, body, now=1794571200 + 10))
        self.assertFalse(v.verify("whsec_test", ts, sig, body + b" ", now=1794571200), "body changed")
        self.assertFalse(v.verify("whsec_other", ts, sig, body, now=1794571200), "other secret")
        self.assertFalse(v.verify("whsec_test", ts, sig, body, now=1794571200 + 301), "too old")
        path = self.file(body, "delivery.json")
        r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "sc_verify_webhook.py"), "--secret", "whsec_test",
                            "--timestamp", ts, "--signature", sig, "--body-file", path, "--tolerance", "999999999"],
                           capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "valid"))

    def test_every_script_has_help(self):
        for name in ("sc_api.py", "sc_hash.py", "sc_upload.py", "sc_verify_webhook.py"):
            r = self.run_script(name, "--help")
            self.assertEqual(r.returncode, 0, name + r.stderr)
            self.assertIn("usage:", r.stdout)


if __name__ == "__main__":
    unittest.main()
