# Limits, errors, retries and idempotency

## Error shape

Every error (except the OAuth endpoints, see [auth](auth.md)) is:

```json
{
  "error": {
    "code": "validation_error",
    "message": "The title is required.",
    "retryable": false,
    "doc_url": "https://api.safecreative.org/v3/docs/en#description/validation_error",
    "request_id": "req_7f3a2c9e10b4",
    "errors": [ { "field": "title", "message": "…" } ],
    "data": { }
  }
}
```

- **Branch on `code`, never on `message`** (localized: English by default, Spanish with `Accept-Language: es`).
- `retryable` says whether repeating the same request may succeed (`true` on 429, 500, 502, 503, 504).
- A `validation_error` lists every field problem at once in `errors` (`field` is a JSON path such as
  `inscriptions[0].percent`): fix them all before retrying.
- `data` carries the details of some codes (below). `incident_id` comes with `500 internal`.
- Quote `request_id` (also in the `X-Request-Id` header of every response) when contacting support.

## Codes

| Code | HTTP | Retry? | What to do |
|---|---|---|---|
| `validation_error` | 400 | No | Fix the request (all of `errors`) |
| `invalid_key`, `revoked_key`, `expired_key`, `invalid_token` | 401 | No | Check the credential ([auth](auth.md)) |
| `insufficient_credits` | 402 | No | Not enough credits (`data.balance`, `data.price` for AI): the person buys them on the website |
| `payment_required` | 402 | No | A purchase is needed: give the person `data.payment_url` (`PaymentRequiredData`) |
| `insufficient_scope`, `forbidden`, `no_account_context`, `section_not_enabled` | 403 | No | Scope, visibility of the actor, application without account, section not in the plan |
| `plan_limit_reached` | 403 | No | The plan does not allow it: read `data.reason` (`PlanLimitData`) |
| `not_found` | 404 | No | Does not exist, was deleted or is not visible to the credential (same answer for the three) |
| `method_not_allowed`, `not_acceptable` | 405, 406 | No | Wrong method or `Accept` |
| `conflict`, `state_conflict` | 409 | No | Already exists / wrong state: read `data.reason` and `data.state` |
| `idempotency_conflict` | 409 | No | The `Idempotency-Key` was used with another request, or the first is still running (`data.reason`) |
| `payload_too_large`, `unsupported_media_type` | 413, 415 | No | Size (`data.max_size`) or type not accepted for the upload `purpose` |
| `rate_limited` | 429 | Yes, after `Retry-After` | Too many requests per minute for this credential |
| `api_quota_exceeded` | 429 | At 00:00 UTC | Daily quota of the section used up: stop and tell the person |
| `not_implemented` | 501 | No | The operation or `purpose` is published as planned, or (sandbox) Safe Stamper has no test mode for it (`data.reason: not_in_sandbox`) |
| `internal` | 500 | Yes, with backoff | Quote `incident_id` |
| `temporarily_unavailable`, `upstream_unavailable` | 503 | Yes, after `Retry-After` | Transient (a dependency such as the certificate generator or the search engine) |

### `403 plan_limit_reached` — `PlanLimitData`

`data.reason` is always present:

| `reason` | Detail | Example |
|---|---|---|
| `service_required` | `data.service`: the service the plan (or the work) lacks | `private_registration`, `copyright_registrations`, `external_rights`, `delegated_registration`, `multiauthorship`, `work_attachments`, `work_relations`, `innocuous_publication`, `work_incidences`, `asset_inventory` (the whole Intangible assets section except `/trademarks/*`) |
| `quota_exceeded` | `data.limit` and `data.quota` (its maximum) | `works`, `works_per_day`, `works_per_month`, `storage`, `inscriptions`, `rights_inscriptions`, `clients` |
| `subscription_required` | — | AI requests, or creative pieces and author's notes, without a paid subscription |
| `no_active_services` | — | claim links on a work without active paid services |

Tell the person what is missing; upgrading or buying happens on the website, never through the API.

### `402 payment_required` — `PaymentRequiredData`

On works: `data.work_code`, `data.state` (`pre_registered`) and `data.payment_url`, the website page where the
person pays. The work was created and waits; once paid, the website registers it (`work.state_changed`). See
[works](works.md#plan-and-payment).

### `409` reasons

`state_conflict` and `forbidden` carry `data.reason` (and often `data.state` or `data.field`). Common ones on works:
`not_registered`, `hidden`, `not_work_admin` and `cannot_manage_work` (with `403 forbidden`), `certificate_not_available`,
`already_published`, `not_published`, `no_file`, `no_creative_pieces`, `already_in_work` (a piece already in the work),
`registering` and `payment_pending` (creative process on a work in those states), `name_locked` (profile). Each operation lists its own in the
reference.

Intangible assets ([intangible assets](intangible-assets.md#datareason-of-the-section)): `409 conflict` with
`duplicates` (`data.matches[]`; repeat with `force: true` only if the person confirms) or `in_use`; `409 state_conflict`
with `final_state`, `registry_locked` (`data.field`), `zk_required` (`data.url`: the person continues on the website),
`deletion_blocked` (`data.block_reason`), `not_versioned`, `not_offered_in_state`, `signature_pending`,
`previous_period`, `single_person`, `not_revocable`, `not_reopenable`, `not_downloadable`, `no_file`, `not_deletable`,
`date_not_editable`, `not_valued`, `valuations_exist`; `400 validation_error` on `origin` with `data.offered[]`;
`402 insufficient_credits` (`credits`) and `403 forbidden` (`spend_not_allowed`) on what spends an Evidence
certification.

## Rate limits and quotas

Three layers:

1. **Rate per credential** (requests per minute): headers `RateLimit-Limit`, `RateLimit-Remaining` and
   `RateLimit-Reset` (seconds to the next minute) on every response; over it, `429 rate_limited` with
   `Retry-After`.
2. **Daily volume per account and section** (reads and writes per UTC day): `429 api_quota_exceeded` with
   `Retry-After` until 00:00 UTC. `GET /me/limits` ([getMyLimits](https://api.safecreative.org/v3/docs/en#getMyLimits))
   shows `requests_per_minute` and, per section, `reads_per_day`, `writes_per_day`, `reads_today`, `writes_today`
   and `resets_at`. `GET /me/usage` gives the daily usage per credential and operation.
3. **Business quotas of the plan** (registrations, storage, credits): `403 plan_limit_reached`,
   `402 insufficient_credits`. `GET /me/plan` ([getMyPlan](https://api.safecreative.org/v3/docs/en#getMyPlan)) shows
   free registrations used and left, the daily cap, storage and credits.

Rules: honour `Retry-After` (seconds); otherwise back off exponentially with jitter (1, 2, 4… up to 30 s). Never retry
in a tight loop, never parallelise to get around the rate, and do not wait for an `api_quota_exceeded` reset inside a
task: report it.

## Idempotency

`Idempotency-Key` header (a UUID; 1–64 visible ASCII characters) on the creating operations that accept it:
`POST /works` ([registerWork](https://api.safecreative.org/v3/docs/en#registerWork)),
`POST /works/{code}/ai-requests` ([createWorkAiRequest](https://api.safecreative.org/v3/docs/en#createWorkAiRequest)),
`POST /webhooks` ([createWebhook](https://api.safecreative.org/v3/docs/en#createWebhook)), the Evidence creations and
the creations of the Intangible assets section (`POST /assets`, `POST /assets/{code}/versions`,
`POST /assets/{code}/documents`, `POST /people`, `POST /assets/{code}/participations`, `POST /assets/{code}/events`,
`POST /review-acts`, `POST /alerts`, `POST /reports`).

- Generate the key **once per intended creation** and persist it before sending. On a timeout, a network error, a
  `429` or a `5xx`, repeat the request **with the same key and the same body**: within 24 hours you get the original
  answer (same status and body, header `X-SC-Idempotent-Replay: true`) and nothing is done twice.
- **Never generate a new key to retry**: that registers the work twice.
- The same key with a different body: `409 idempotency_conflict` (`data.reason: different_request`); while the first
  request is still running: `409 idempotency_conflict` (`in_progress`): wait and repeat.
- Error answers are not stored (the key can be reused after fixing the request), except `402 payment_required` with
  `data.payment_url`, which already created the work and its purchase and is returned again.
- The key is bound to the credential and the account.

Requests without idempotency (other `POST`, `PUT`, `PATCH`, `DELETE`): retry only on `429 rate_limited` and `503`,
which mean nothing was done. After a timeout, **read before writing again** (for example `GET /works?sha1=…` or the
list of the resource) to find out whether the first attempt took effect.

## Language and headers

- `Accept-Language: es` for Spanish messages and names (English by default); catalogs and certificates also take
  `lang` (`en`, `es`).
- Every response carries `X-Request-Id` and `X-SC-Environment` (`live` or `test`).
- Timestamps are UTC RFC 3339 with `Z`; dates are `YYYY-MM-DD`; amounts are decimal strings with `currency`.
- Lists are pages: `{ "items": [...], "next_cursor": "…" | null, "total": … }`; pass `next_cursor` as `cursor`,
  `limit` 1–200 (50 by default). `next_cursor` is opaque: never build or edit one.
