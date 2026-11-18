#!/usr/bin/env python3
"""Minimal Safe Creative API v3 client (Python 3.8+, standard library only).

Reads the credential from SC_API_KEY (an API key sc_test_... or sc_live_..., or an OAuth access token). The base URL
is --base, else SC_API_BASE, else chosen by the key: sc_test_ keys go to the sandbox
(https://sandbox.safecreative.org/v3), anything else to production (https://api.safecreative.org/v3).
Prints the JSON response on standard output; the HTTP status and X-Request-Id go to standard error.
Exits 1 on an API error (the error body is printed), 2 on a usage error or a refused live write.

    export SC_API_KEY=sc_test_...
    python3 sc_api.py get /me
    python3 sc_api.py get /works --query state=registered --query limit=20
    python3 sc_api.py post /works --json @work.json --idempotency-key auto
    python3 sc_api.py wait-operation op_Vb81kQz3RtYp
    python3 sc_api.py wait-work 2611133345870 --state registered
    python3 sc_api.py post /works --json @work.json --dry-run      # shows the request, sends nothing

Safety:
  * A write (anything but GET) with a sc_live_ key is refused unless --yes-live is given: live registrations are
    permanent, dated evidence and may create purchases. Confirm with the user first.
  * --dry-run prints the request (with the credential redacted) and sends nothing.

Retry policy:
  * GET, and any request with an Idempotency-Key: retried on network errors, 429 rate_limited and 5xx, with the same
    body and key, honouring Retry-After and otherwise exponential backoff.
  * Other writes: retried only on 429 rate_limited and 503, which mean the request was not carried out.
  * 429 api_quota_exceeded (daily quota, resets at 00:00 UTC) and any Retry-After over two minutes are not waited for:
    the error is reported.
"""
import argparse
import json
import os
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

PRODUCTION = "https://api.safecreative.org/v3"
SANDBOX = "https://sandbox.safecreative.org/v3"
USER_AGENT = "sc_api.py/1.0 (safecreative-api-skill)"
MAX_ATTEMPTS = 5
MAX_WAIT_SECONDS = 120
RETRYABLE_STATUS = (500, 502, 503, 504)


class ApiError(Exception):
    """An error answer of the API: status, parsed body and the error code (branch on it, never on the message)."""

    def __init__(self, status, body, headers=None):
        self.status = status
        self.body = body
        self.headers = headers or {}
        err = body.get("error") if isinstance(body, dict) else None
        if isinstance(err, dict):
            self.code = err.get("code")
        elif isinstance(body, dict) and isinstance(body.get("error"), str):
            self.code = body.get("error")  # OAuth endpoints (RFC 6749 shape)
        else:
            self.code = None
        super().__init__(f"HTTP {status} {self.code or ''}".strip())


class LiveWriteRefused(Exception):
    pass


def default_base(key):
    """Base URL for a credential: SC_API_BASE wins; sc_test_ keys belong to the sandbox."""
    env = os.environ.get("SC_API_BASE")
    if env:
        return env
    return SANDBOX if (key or "").startswith("sc_test_") else PRODUCTION


class Client:
    def __init__(self, key, base=None, lang=None, scenario=None, timeout=60, allow_live_writes=False, dry_run=False,
                 log=sys.stderr):
        if not key and not dry_run:
            raise SystemExit("sc_api: set SC_API_KEY (start with a sc_test_ key on the sandbox)")
        self.key = key or ""
        self.base = (base or default_base(self.key)).rstrip("/")
        self.lang = lang
        self.scenario = scenario
        self.timeout = timeout
        self.allow_live_writes = allow_live_writes
        self.dry_run = dry_run
        self.log = log

    @property
    def live(self):
        return self.key.startswith("sc_live_")

    def url(self, path):
        if path.startswith("http://") or path.startswith("https://"):
            return path
        if not path.startswith("/"):
            path = "/" + path
        if self.base.endswith("/v3") and path.startswith("/v3/"):
            path = path[3:]
        return self.base + path

    def request(self, method, path, body=None, query=None, idempotency_key=None):
        """Sends the request with the retry policy above; returns (status, parsed JSON or None, headers).

        The headers are case-insensitive (`headers.get("x-request-id")` works)."""
        method = method.upper()
        url = self.url(path)
        if query:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(query)
        data = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Authorization": "Bearer " + self.key, "Accept": "application/json", "User-Agent": USER_AGENT}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if self.lang:
            headers["Accept-Language"] = self.lang
        if self.scenario:
            headers["X-SC-Sandbox-Scenario"] = self.scenario
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        if self.dry_run:
            redacted = (self.key[:12] if len(self.key) >= 24 else self.key[:8]) + "…" if self.key else "<SC_API_KEY>"
            shown = dict(headers, Authorization="Bearer " + redacted)
            return 0, {"dry_run": True, "method": method, "url": url, "headers": shown, "body": body}, {}
        if method != "GET" and self.live and not self.allow_live_writes:
            raise LiveWriteRefused(
                f"refusing {method} {path} with a sc_live_ key: it acts on real data. Confirm with the user, then "
                "repeat with --yes-live (or use a sc_test_ key on the sandbox).")
        idempotent = method == "GET" or bool(idempotency_key)
        for attempt in range(1, MAX_ATTEMPTS + 1):
            req = urllib.request.Request(url, data=data, method=method, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    raw = resp.read()
                    return resp.status, (json.loads(raw) if raw else None), resp.headers
            except urllib.error.HTTPError as e:
                raw = e.read()
                try:
                    parsed = json.loads(raw) if raw else None
                except ValueError:
                    parsed = {"raw": raw.decode("utf-8", "replace")}
                err = ApiError(e.code, parsed, e.headers)
                retry_after = e.headers.get("Retry-After")
                if not self._retryable(err, idempotent) or attempt == MAX_ATTEMPTS:
                    raise err
                wait = self._delay(attempt, retry_after)
                if wait is None:
                    raise err
                self._say(f"HTTP {e.code} {err.code or ''}; retrying in {wait:.1f}s")
                time.sleep(wait)
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                # The outcome is unknown: only a GET or a request with an Idempotency-Key can be repeated safely.
                if not idempotent or attempt == MAX_ATTEMPTS:
                    raise
                wait = self._delay(attempt, None)
                self._say(f"{e}; retrying in {wait:.1f}s")
                time.sleep(wait)
        raise AssertionError("unreachable")

    @staticmethod
    def _retryable(err, idempotent):
        if err.status == 429:
            return err.code != "api_quota_exceeded"
        if idempotent:
            return err.status in RETRYABLE_STATUS
        return err.status == 503

    @staticmethod
    def _delay(attempt, retry_after):
        if retry_after and retry_after.strip().isdigit():
            seconds = int(retry_after.strip())
            return None if seconds > MAX_WAIT_SECONDS else float(seconds)
        return min(30.0, 2.0 ** attempt) + random.random()

    def _say(self, message):
        if self.log:
            print("sc_api: " + message, file=self.log)

    # --- helpers --------------------------------------------------------------------------------------------------

    def get(self, path, **query):
        return self.request("GET", path, query={k: v for k, v in query.items() if v is not None} or None)

    def wait_operation(self, operation_id, interval=3, timeout=900):
        """Polls GET /operations/{operation_id} until status is done or failed (or the timeout passes)."""
        deadline = time.time() + timeout
        while True:
            status, body, headers = self.get("/operations/" + urllib.parse.quote(operation_id))
            if self.dry_run or body.get("status") in ("done", "failed") or time.time() > deadline:
                return status, body, headers
            self._say(f"{operation_id} {body.get('status')}")
            time.sleep(interval)

    def wait_work(self, code, state="registered", interval=3, timeout=600):
        """Polls GET /works/{code} until the work reaches `state` (or a final state, or the timeout passes)."""
        deadline = time.time() + timeout
        while True:
            status, body, headers = self.get("/works/" + urllib.parse.quote(code))
            current = body.get("state")
            if self.dry_run or current in (state, "deleted", "rejected") or time.time() > deadline:
                return status, body, headers
            self._say(f"work {code} {current}")
            time.sleep(interval)


def load_json_arg(value):
    """--json accepts JSON text, @file or - (standard input)."""
    if value is None:
        return None
    if value == "-":
        return json.load(sys.stdin)
    if value.startswith("@"):
        with open(value[1:], encoding="utf-8") as f:
            return json.load(f)
    return json.loads(value)


def parse_query(items):
    query = []
    for item in items or []:
        if "=" not in item:
            raise SystemExit(f"sc_api: --query expects key=value, got {item!r}")
        query.append(tuple(item.split("=", 1)))
    return query


def common_options(p):
    p.add_argument("--base", help="API base URL (default: SC_API_BASE, or chosen by the key prefix)")
    p.add_argument("--lang", choices=["en", "es"], help="Accept-Language for messages and names")
    p.add_argument("--scenario", help="X-SC-Sandbox-Scenario header (sandbox only, e.g. sandbox-rate-limited)")
    p.add_argument("--yes-live", action="store_true", help="allow a write with a sc_live_ key (confirm with the user first)")
    p.add_argument("--dry-run", action="store_true", help="print the request instead of sending it")
    p.add_argument("-v", "--verbose", action="store_true", help="also print the rate limit headers")


def main(argv=None):
    p = argparse.ArgumentParser(description="Minimal Safe Creative API v3 client (credential in SC_API_KEY).",
                                epilog="Reference: https://api.safecreative.org/v3/docs/en")
    sub = p.add_subparsers(dest="cmd", required=True)
    for method in ("get", "post", "put", "patch", "delete"):
        s = sub.add_parser(method, help=f"{method.upper()} PATH, relative to the base URL (/me, /works…)")
        s.add_argument("path")
        s.add_argument("--query", action="append", metavar="KEY=VALUE", help="query parameter (repeatable)")
        if method != "get":
            s.add_argument("--json", help="JSON body: text, @file or - for standard input")
            s.add_argument("--idempotency-key", help='Idempotency-Key header; "auto" generates a UUID (printed on stderr)')
        common_options(s)
    s = sub.add_parser("wait-operation", help="poll GET /operations/{operation_id} until done or failed")
    s.add_argument("operation_id")
    s.add_argument("--interval", type=int, default=3)
    s.add_argument("--timeout", type=int, default=900)
    common_options(s)
    s = sub.add_parser("wait-work", help="poll GET /works/{code} until the work reaches a state")
    s.add_argument("code")
    s.add_argument("--state", default="registered")
    s.add_argument("--interval", type=int, default=3)
    s.add_argument("--timeout", type=int, default=600)
    common_options(s)
    a = p.parse_args(argv)

    c = Client(os.environ.get("SC_API_KEY"), a.base, a.lang, a.scenario, allow_live_writes=a.yes_live,
               dry_run=a.dry_run)
    try:
        if a.cmd == "wait-operation":
            status, body, headers = c.wait_operation(a.operation_id, a.interval, a.timeout)
        elif a.cmd == "wait-work":
            status, body, headers = c.wait_work(a.code, a.state, a.interval, a.timeout)
        else:
            key = getattr(a, "idempotency_key", None)
            if key == "auto":
                key = str(uuid.uuid4())
                print(f"sc_api: Idempotency-Key {key} (reuse it to retry this request)", file=sys.stderr)
            body = load_json_arg(getattr(a, "json", None))
            status, body, headers = c.request(a.cmd.upper(), a.path, body, parse_query(a.query), key)
    except LiveWriteRefused as e:
        print(f"sc_api: {e}", file=sys.stderr)
        return 2
    except ApiError as e:
        print(f"HTTP {e.status}" + (f" (request {e.headers.get('X-Request-Id')})" if e.headers.get("X-Request-Id") else ""),
              file=sys.stderr)
        if e.headers.get("Retry-After"):
            print(f"Retry-After: {e.headers.get('Retry-After')}", file=sys.stderr)
        print(json.dumps(e.body, indent=2, ensure_ascii=False))
        return 1
    if not a.dry_run:
        line = f"HTTP {status}"
        if headers.get("X-Request-Id"):
            line += f" (request {headers.get('X-Request-Id')})"
        if headers.get("X-SC-Idempotent-Replay") == "true":
            line += " [idempotent replay]"
        if headers.get("X-SC-Environment"):
            line += f" [{headers.get('X-SC-Environment')}]"
        print(line, file=sys.stderr)
        if a.verbose:
            for h in ("RateLimit-Limit", "RateLimit-Remaining", "RateLimit-Reset"):
                if headers.get(h):
                    print(f"{h}: {headers.get(h)}", file=sys.stderr)
    if body is not None:
        print(json.dumps(body, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
