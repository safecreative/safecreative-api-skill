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
- Only API keys work on the sandbox (no OAuth clients, operators or departments for now).

## What is different

| | Sandbox |
|---|---|
| Probative value | none: every PDF carries a "SANDBOX" watermark, timestamps come from a test authority, nothing is anchored in a blockchain |
| Purchases | none: a `402 payment_required` carries a fictitious `data.payment_url` and works never show `payment_url` |
| Plan quotas | real, so `403 plan_limit_reached` can be tested |
| AI credits | fictitious and never spent |
| Email | never reaches third parties: only addresses of sandbox accounts receive mail, with `[SANDBOX]` in the subject |
| Webhooks | real deliveries to the endpoints you subscribe with the sandbox key |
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
| `sandbox-insufficient-credits` | file name of `POST /evidence/files` (prefix) | `402 insufficient_credits` | planned |

Examples:

```bash
python3 scripts/sc_api.py get /me --scenario sandbox-rate-limited          # always 429: exercises your retry path
python3 scripts/sc_api.py post /works --idempotency-key auto --json \
  '{"title": "sandbox-payment-required demo", "work_type": "music", "license": "copyright", "file": {"upload_id": "upl_…"}}'
```

Test each error path of an integration this way before going to production.
