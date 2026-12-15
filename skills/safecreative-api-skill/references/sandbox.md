# Sandbox

`https://sandbox.safecreative.org/v3` runs the **same version and contract** as production with its own data and
**no probative value**. Develop, test and let agents experiment there; switching to production is a change of key
(`sc_test_…` → `sc_live_…`) and base URL.

## Getting in

- There is no sign-up on the sandbox: the person creates a **sandbox key** (`sc_test_…`) in My account › API of their
  real account (`https://www.safecreative.org/settings/api`). The first one provisions a sandbox copy of the account
  (same user code, name and email; no password, there is no website there) with the **same plan** as production. The
  key and its revocation are copied to the sandbox within moments; My account › API shows the state.
- In the same place, the owner can switch the **plan of the sandbox account** to try features of another plan before
  buying it. It does not touch production.
- `GET /me` answers `environment: test`, and every response carries `X-SC-Environment: test`.
- Only API keys work on the sandbox (no OAuth clients, operators or departments for now). The MCP server reaches the
  sandbox the same way: a `sc_test_` key as the credential of the connection.

## What is different

| | Sandbox |
|---|---|
| Probative value | none: every PDF carries a "SANDBOX" watermark, timestamps come from a test authority, nothing is anchored in a blockchain |
| Purchases | none: a `402 payment_required` carries a fictitious `data.payment_url` and works never show `payment_url` |
| Plan quotas | real, so `403 plan_limit_reached` can be tested |
| AI credits | fictitious and never spent |
| Email | never reaches third parties: only addresses of sandbox accounts receive mail, with `[SANDBOX]` in the subject |
| Webhooks | real deliveries to the endpoints you subscribe with the sandbox key |
| Evidence | Safe Stamper's test mode: no credits, PDFs marked «SANDBOX – SIN VALIDEZ» without qualified seal, NOM-151 or blockchain, no SMS, mail to third parties only when they are the account holder |
| Intangible assets | the whole section with your own data; what it seals in Safe Stamper (documents sent to sign, the identification act, the appraisal report, review acts) runs in test mode and spends nothing |
| Public queries | `GET /public/works/{code}` answers from the sandbox data; nothing is indexable |
| Data | ephemeral: works older than 90 days are deleted, and so are accounts with no activity (no sandbox key created or used) for 90 days; the next sandbox key provisions the account again |

## Scenarios (magic values)

Like a payment provider's test cards: on the sandbox only, these values force a response so you can test error
paths that depend on state. On production they are ordinary input. One format everywhere: lowercase, hyphens, the
`sandbox-` prefix. The list is in the contract (`x-sc-sandbox-scenarios`, at the root and per operation).

| Value | Where | Effect | Status |
|---|---|---|---|
| `sandbox-rate-limited` | header `X-SC-Sandbox-Scenario` on any authenticated request | `429 rate_limited` with `Retry-After` (an unknown value is ignored) | available |
| `sandbox-quota-exceeded` | `title` of `POST /works` (prefix) | `403 plan_limit_reached` (`data.reason: quota_exceeded`, `data.scenario`) | available |
| `sandbox-rejected` | `title` of `POST /works` (prefix) | the work is registered and deleted at once: the answer shows `state: rejected`, later reads answer `404` and `work.state_changed` is emitted | available |
| `sandbox-fetch-failed` | `file.url` of `POST /works` (contains) | no work is created: `202` with the operation already `failed` (`url_fetch_failed`) and `work.url_fetch_failed` is emitted | available |
| `sandbox-payment-required` | `title` of `POST /works` (prefix), with `finalize: true` | the work is created pre-registered and the answer is `402 payment_required` with a fictitious `data.payment_url` | available |
| `sandbox-insufficient-credits` | file name of `POST /evidence/files` (prefix), or the last segment of the path of `url` in `POST /evidence/web-captures` | `402 insufficient_credits` | available |
| `sandbox-timeout` | `url` of `POST /evidence/web-captures` (contains) | the operation ends in `failed` (`web_capture_failed`) and `evidence.web_capture.failed` is emitted | available |
| `sandbox-rejected@sandbox.safecreative.org` | `recipient.email` of `POST /evidence/notifications` | nothing is sent: `201` with the notification already `rejected`, and `evidence.notification.rejected` is emitted | available |
| `sandbox-quota-exceeded` | `name` of `POST /assets` (prefix) | `403 plan_limit_reached` (`data.reason: quota_exceeded`, `data.scenario`) | available |
| `sandbox-duplicates` | `name` of `POST /assets` (prefix) | `409 conflict` with `data.reason: duplicates`, `data.scenario` and a fictitious match in `data.matches[]` (its `code` answers `404` if followed), after validating the body as a real one; with `force: true` the asset is created | available |
| `sandbox-insufficient-credits` | file name (prefix) of the upload in `send_to_sign.upload_id` of `POST /assets/{code}/documents` | `402 insufficient_credits` (`data.reason: credits`, `data.scenario`); nothing is sent to sign | available |
| `sandbox-zk-required` | file name (prefix) of the upload in `upload_id` of `POST /assets/{code}/documents`, with `modality: standard` | `409 state_conflict` with `data.reason: zk_required`, `data.url` and `data.scenario`, as when the zero-knowledge policy of the account requires an encrypted registration; nothing is registered | available |
| `sandbox-insufficient-credits` | file name (prefix) of the upload in `report.upload_id` of `PUT /assets/{code}/valuation/appraised` | `402 insufficient_credits` (`data.reason: credits`, `data.scenario`); nothing is sealed | available |
| `sandbox-notice-sent` | `title` of `POST /alerts` (prefix) | the alert is created and one of its notices is recorded as sent at once: `asset.alert.notice` is emitted right after `asset.alert.created`, without waiting for the daily job | available |
| `sandbox-report-failed` | `filters.q` of `POST /reports` (prefix) | no report is generated: `202` with the operation already `failed` (`portfolio_report_failed`) and `operation.failed` is emitted | available |

No magic value for `POST /review-acts`, `origin: generated` or the download of a trademark registration document: they
take no free input. Their `402 insufficient_credits` is reproduced by exhausting the credits of the sandbox account.

Examples:

```bash
python3 scripts/sc_api.py get /me --scenario sandbox-rate-limited          # always 429: exercises your retry path
python3 scripts/sc_api.py post /works --idempotency-key auto --json \
  '{"title": "sandbox-payment-required demo", "work_type": "music", "license": "copyright", "file": {"upload_id": "upl_…"}}'
python3 scripts/sc_api.py post /reports --idempotency-key auto --json '{"filters": {"q": "sandbox-report-failed"}}'
```

Test each error path of an integration this way before going to production.
