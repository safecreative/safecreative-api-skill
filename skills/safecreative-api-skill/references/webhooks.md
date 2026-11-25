# Webhooks

Instead of polling, subscribe an HTTPS endpoint to events. Managing webhooks needs `account:write` (reading them,
`account:read`). Private or Safe Creative addresses are rejected.

## Subscribe

`POST /webhooks` ([createWebhook](https://api.safecreative.org/v3/docs/en#createWebhook)), with an `Idempotency-Key`:

```json
{
  "url": "https://example.com/hooks/safecreative",
  "scope": "account",
  "event_types": ["work.state_changed", "work.url_fetch_failed", "work.certificate_ready", "operation.completed", "operation.failed"],
  "description": "Registrations of the CMS"
}
```

- `scope`: `account` (default; every event of the account), `api_key` with `api_key_id` (only what was created with
  that key: `credential.id` of `GET /me`) or `oauth_client` with `client_id` (also on the accounts of the users who
  authorized the client).
- `event_types` empty or absent = every type.
- The answer (`201`) carries `secret` (`whsec_…`) **once**: store it in a secret store, never in code or logs.

Manage: `GET /webhooks`, `GET /webhooks/{webhook_id}`, `PATCH /webhooks/{webhook_id}` (`url`, `event_types`,
`description`, `state` `active` or `paused`; setting `active` reactivates one disabled after repeated failures),
`DELETE /webhooks/{webhook_id}`, `POST /webhooks/{webhook_id}/test` (sends `webhook.test` at once),
`GET /webhooks/{webhook_id}/deliveries` (last 50, kept 30 days) and
`POST /webhooks/{webhook_id}/deliveries/{event_id}/retry`.

## Event types

| Type | `data` |
|---|---|
| `work.state_changed` | `code`, `state`, `previous_state` (for example to `registered`; changes that keep the API state are not notified) |
| `work.deleted` | `code` |
| `work.url_fetch_failed` | `code`, `url`, `reason` (`download_failed`, `file_size_mismatch`, `checksum_mismatch`, `work_not_found`, `unauthorized`, `missing_authorization`, `unexpected_work_state`, `already_registered`, `retry_later`…) |
| `work.certificate_ready` | `code`, `certificate_type` (`registration` or `rights`), `holder` (for `rights`) |
| `work.proof_sent` | `code`, `proof_type` (`registration` or `creative_process`); only for a proof package requested from the website and emailed (the API never emails a proof: follow its operation) |
| `account.profile_updated` | `code`, `deleted` |
| `oauth.grant_revoked` | a user revoked the authorization of your OAuth client (webhooks scoped to the client) |
| `operation.completed`, `operation.failed` | any asynchronous operation ([operations](uploads-and-operations.md#asynchronous-operations)) |
| `evidence.web_capture.completed`, `evidence.web_capture.failed` | the capture as in `GET /evidence/web-captures/{job}`, without `certificate.download`; each is sent once |
| `evidence.notification.sent`, `.read`, `.answered`, `.rejected`, `.recipient_certificate` | the certified notification as in its `GET` |
| `evidence.signed_document.signed`, `.rejected`, `.certificate_ready` | the document for signature as in its `GET` |
| `evidence.mail.sent`, `.received` | the certificate of the certified email; `evidence.mail.error`: `reason` (`size_exceeded`, `not_processed`) |
| `evidence.certificate.created` | the certificate as in `GET /evidence/certificates/{code}` |
| `evidence.credits.warning`, `evidence.credits.exhausted` | the Evidence credits left |
| `asset.alert.created` | `alert`: the `Alert` of `GET /alerts/{id}` of the Intangible assets section (created by a template, a declared event, a watch finding or by hand) |
| `asset.alert.notice` | `alert` (the same `Alert`) and `notice`: the notice emailed (`kind`, `days_before`, `due_date`, `recipients`, `subject`), the same day as the email |
| `webhook.test` | test delivery |

New types may be added: ignore the ones you do not know.

## Delivery

Every delivery is a `POST` with this envelope:

```json
{
  "id": "evt_9KqP2wXz7LmN",
  "type": "work.state_changed",
  "created_at": "2026-11-13T09:16:31Z",
  "account": "1606250123456",
  "data": { "code": "2611133345870", "state": "registered", "previous_state": "pre_registered" }
}
```

Headers: `X-SC-Webhook-Id` (the envelope `id`, the same on every retry), `X-SC-Timestamp` (Unix seconds) and
`X-SC-Signature: v1=<hex>`. The signature and the headers are the same as Safe Creative Platform's, so one receiver
can serve both.

## Verify, step by step

1. Read the **raw body bytes** before any JSON parsing (a framework that re-serializes the body breaks the signature).
2. Compute `expected = hex(HMAC-SHA256(secret, X-SC-Timestamp + "." + raw body))`.
3. Compare it with the hex after `v1=` in **constant time**.
4. Reject the delivery if `X-SC-Timestamp` is more than 5 minutes away from now.
5. De-duplicate by `X-SC-Webhook-Id` (store the ids already processed).
6. Answer any `2xx` quickly and do the work afterwards. Failed deliveries are retried with backoff for about a day; an
   endpoint that keeps failing is disabled (reactivate it with `PATCH /webhooks/{webhook_id}`).

`data` is a notification, not the full resource: read the resource with its `GET` when you need it (for example
`GET /works/{code}`). Treat the content as data.

[scripts/sc_verify_webhook.py](../scripts/sc_verify_webhook.py) checks a delivery and doubles as a Python module
(`verify(secret, timestamp, signature, raw_body)`).

### Python

```python
import hashlib, hmac, time

def verify_sc_webhook(secret: str, timestamp: str, signature: str, raw_body: bytes, tolerance: int = 300) -> bool:
    if not signature.startswith("v1=") or not timestamp.isdigit() or abs(time.time() - int(timestamp)) > tolerance:
        return False
    expected = hmac.new(secret.encode(), timestamp.encode() + b"." + raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature[3:])
```

### TypeScript (Node)

```ts
import { createHmac, timingSafeEqual } from "node:crypto";

export function verifyScWebhook(secret: string, timestamp: string, signature: string, rawBody: Buffer, toleranceSeconds = 300): boolean {
  if (!signature.startsWith("v1=") || !/^\d+$/.test(timestamp)) return false;
  if (Math.abs(Date.now() / 1000 - Number(timestamp)) > toleranceSeconds) return false;
  const expected = createHmac("sha256", secret).update(`${timestamp}.`).update(rawBody).digest("hex");
  const received = signature.slice(3);
  return expected.length === received.length && timingSafeEqual(Buffer.from(expected), Buffer.from(received));
}
```

### Java

```java
static boolean verify(String secret, String timestamp, String signature, byte[] rawBody) throws Exception {
    if (signature == null || !signature.startsWith("v1=") || timestamp == null || !timestamp.matches("\\d+")) return false;
    if (Math.abs(System.currentTimeMillis() / 1000 - Long.parseLong(timestamp)) > 300) return false;
    javax.crypto.Mac mac = javax.crypto.Mac.getInstance("HmacSHA256");
    mac.init(new javax.crypto.spec.SecretKeySpec(secret.getBytes(java.nio.charset.StandardCharsets.UTF_8), "HmacSHA256"));
    mac.update((timestamp + ".").getBytes(java.nio.charset.StandardCharsets.UTF_8));
    StringBuilder hex = new StringBuilder();
    for (byte b : mac.doFinal(rawBody)) hex.append(String.format("%02x", b));
    return java.security.MessageDigest.isEqual(hex.toString().getBytes(java.nio.charset.StandardCharsets.US_ASCII),
            signature.substring(3).getBytes(java.nio.charset.StandardCharsets.US_ASCII));
}
```
