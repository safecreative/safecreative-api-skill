#!/usr/bin/env python3
"""Two-step file upload of the Safe Creative API v3 (Python 3.8+, standard library only).

  1. POST /uploads with file_name, size, content_type and purpose  -> upload_id, upload_url, method
  2. PUT the bytes to upload_url exactly as given, WITHOUT Authorization (the single-use URL is the credential);
     or POST multipart/form-data with the `file_field` when the upload asks for POST
  3. poll GET /uploads/{upload_id} until state is ready (or failed / expired)

Prints the upload_id on standard output (the whole Upload with --json) and checks that the `sha1` the server computed
matches the local file. Reference the upload_id once, within 24 hours, from the operation of its purpose
(work_file -> POST /works, work_attachment -> POST /works/{code}/attachments, work_thumbnail ->
PUT /works/{code}/thumbnail, collection_image -> PUT /collections/{code}/image, client_image ->
PUT /clients/{client_id}/image).

Credential and base URL as in sc_api.py (SC_API_KEY, SC_API_BASE). With a sc_live_ key it needs --yes-live.

    export SC_API_KEY=sc_test_...
    python3 sc_upload.py song.mp3                               # purpose work_file
    python3 sc_upload.py --purpose work_attachment lyrics.pdf
    python3 sc_upload.py --json cover.png --purpose collection_image
    python3 sc_upload.py --dry-run song.mp3                     # shows the first request, sends nothing
"""
import argparse
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sc_api import USER_AGENT, ApiError, Client, LiveWriteRefused  # noqa: E402
from sc_hash import file_fingerprints  # noqa: E402

PURPOSES = ["work_file", "work_thumbnail", "work_attachment", "collection_image", "client_image",
            "asset_document", "ingest_document", "evidence_file", "signed_document_pdf", "notification_attachment"]
FINAL_STATES = ("ready", "consumed", "failed", "expired")


def send_content(upload, path, content_type, timeout=3600):
    """Step 2: sends the bytes to upload_url as given, never with Authorization. Returns the parsed answer."""
    url = upload["upload_url"]
    size = os.path.getsize(path)
    headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
    if (upload.get("method") or "PUT").upper() == "POST":
        field = upload.get("file_field") or "file"
        boundary = "sc-" + uuid.uuid4().hex
        filename = os.path.basename(path).replace('"', "")
        with open(path, "rb") as f:
            payload = f.read()
        body = (f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
                f"Content-Type: {content_type}\r\n\r\n").encode("utf-8") + payload + f"\r\n--{boundary}--\r\n".encode("ascii")
        headers["Content-Type"] = "multipart/form-data; boundary=" + boundary
        headers["Content-Length"] = str(len(body))
        req = urllib.request.Request(url, data=body, method="POST", headers=headers)
        return _send(req, timeout)
    headers["Content-Type"] = content_type
    headers["Content-Length"] = str(size)
    with open(path, "rb") as f:  # streamed: urllib reads the file object as it sends it
        req = urllib.request.Request(url, data=f, method="PUT", headers=headers)
        return _send(req, timeout)


def _send(req, timeout):
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            parsed = json.loads(raw) if raw else None
        except ValueError:
            parsed = {"raw": raw.decode("utf-8", "replace")}
        raise ApiError(e.code, parsed, e.headers)


def upload(client, path, purpose="work_file", content_type=None, interval=2, timeout=600, log=sys.stderr):
    """Runs the three steps and returns the final Upload (a dict). Raises ApiError or RuntimeError."""
    size = os.path.getsize(path)
    content_type = content_type or mimetypes.guess_type(path)[0] or "application/octet-stream"
    new_upload = {"file_name": os.path.basename(path), "size": size, "content_type": content_type, "purpose": purpose}
    status, created, _ = client.request("POST", "/uploads", new_upload)
    if client.dry_run:
        return created
    upload_id = created["upload_id"]
    print(f"sc_upload: {upload_id} created; sending {size} bytes ({created.get('method') or 'PUT'})", file=log)
    sent = send_content(created, path, content_type)
    print(f"sc_upload: content received ({sent.get('state')})", file=log)
    deadline = time.time() + timeout
    current = created
    while True:
        _, current, _ = client.get("/uploads/" + urllib.parse.quote(upload_id))
        if current.get("state") in FINAL_STATES or time.time() > deadline:
            break
        print(f"sc_upload: {upload_id} {current.get('state')}", file=log)
        time.sleep(interval)
    if current.get("state") != "ready":
        raise RuntimeError(f"upload {upload_id} ended {current.get('state')}: {current.get('error') or 'timeout'}")
    local_sha1 = file_fingerprints(path, ("sha1",))[0]["sha1"]
    if current.get("sha1") and current["sha1"].lower() != local_sha1:
        raise RuntimeError(f"upload {upload_id}: the server has sha1 {current['sha1']}, the local file {local_sha1}")
    return current


def main(argv=None):
    p = argparse.ArgumentParser(description="Two-step upload to the Safe Creative API v3; prints the upload_id.",
                                epilog="Reference: https://api.safecreative.org/v3/docs/en#createUpload")
    p.add_argument("file")
    p.add_argument("--purpose", choices=PURPOSES, default="work_file", help="what the upload is for (default work_file)")
    p.add_argument("--content-type", help="MIME type (guessed from the file name by default)")
    p.add_argument("--interval", type=int, default=2, help="seconds between status polls")
    p.add_argument("--timeout", type=int, default=600, help="seconds to wait for ready")
    p.add_argument("--json", action="store_true", help="print the final Upload instead of the upload_id")
    p.add_argument("--base", help="API base URL (default: SC_API_BASE, or chosen by the key prefix)")
    p.add_argument("--yes-live", action="store_true", help="allow it with a sc_live_ key (confirm with the user first)")
    p.add_argument("--dry-run", action="store_true", help="print the first request instead of sending anything")
    a = p.parse_args(argv)
    if not os.path.isfile(a.file):
        print(f"sc_upload: no such file: {a.file}", file=sys.stderr)
        return 2
    client = Client(os.environ.get("SC_API_KEY"), a.base, allow_live_writes=a.yes_live, dry_run=a.dry_run)
    try:
        result = upload(client, a.file, a.purpose, a.content_type, a.interval, a.timeout)
    except LiveWriteRefused as e:
        print(f"sc_upload: {e}", file=sys.stderr)
        return 2
    except ApiError as e:
        print(f"sc_upload: HTTP {e.status} {e.code or ''}".rstrip(), file=sys.stderr)
        print(json.dumps(e.body, indent=2, ensure_ascii=False))
        return 1
    except RuntimeError as e:
        print(f"sc_upload: {e}", file=sys.stderr)
        return 1
    if a.dry_run or a.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(result["upload_id"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
