# Authentication

Every request carries `Authorization: Bearer <credential>`. There are no anonymous routes except the contract
(`GET /openapi.yaml`, `GET /openapi.json`), the reference page (`GET /docs`), the content of an upload
(`PUT /uploads/{upload_id}/content`, whose URL is the credential) and temporary downloads (`GET /downloads/{token}`).

## API keys (one account)

| Prefix | Server | Data |
|---|---|---|
| `sc_test_…` | `https://sandbox.safecreative.org/v3` | your own sandbox copy of the account; nothing has probative value |
| `sc_live_…` | `https://api.safecreative.org/v3` | real data: registrations are permanent, dated evidence |

- Keys are created by a person in **My account › API** of their Safe Creative account (`https://www.safecreative.org/settings/api`),
  choosing *Production* or *Sandbox*. The secret is shown **once**. The API cannot create keys.
- A key acts on the account with the visibility of the user who created it: the owner, or an operator (an operator
  without the admin role only sees its own works and those of its departments).
- A key only works on its own server: a `sc_test_` key on production, or the other way round, answers
  `401 invalid_key` (the message says which server the key belongs to).
- Read the key from an environment variable or a secret store (`SC_API_KEY`); never hardcode, log, echo or commit it.
- Develop and test with a `sc_test_` key on the sandbox ([sandbox](sandbox.md)); switching to production is a change
  of key and base URL.

Check a key with `GET /me` ([getMe](https://api.safecreative.org/v3/docs/en#getMe)):

```json
{
  "environment": "test",
  "account": { "code": "1606250123456", "name": "Jane Doe", "type": "individual", "country": "ES" },
  "actor": { "code": "1606250123456", "name": "Jane Doe", "role": "owner" },
  "plan": { "code": "business", "name": "Business" },
  "credential": { "type": "api_key", "id": "1042", "name": "CI", "key_prefix": "sc_test_7Hq2" },
  "scopes": ["account:read", "catalog:read", "works:read", "works:write"],
  "sections": ["common", "pi"]
}
```

`environment` is `live` or `test`. `credential.id` is what a webhook accepts as its scope and what `GET /works`
filters with `api_key_id`. `sections` are the sections enabled for the account (`common`, `pi`, `iac`, `evidence`).

The rest of the account (`account:read`; `account:write` to change it):

- `GET /me/plan`, `GET /me/limits`, `GET /me/usage`: plan, quotas and consumption ([limits](limits-and-errors.md)).
- `GET /me/profile` ([getMyProfile](https://api.safecreative.org/v3/docs/en#getMyProfile)): the account's own details,
  not the operator's. `PATCH /me/profile` changes only the fields sent (an empty string clears a text field); owner
  and administrator operators only (`403 forbidden`); the email address cannot be changed through the API, and the
  name is locked once the identity is verified or the account has registered works in its own name
  (`409 state_conflict`, `data.reason` `name_locked`).
- `GET /me/invoices` ([listMyInvoices](https://api.safecreative.org/v3/docs/en#listMyInvoices)): newest first; owner
  only (`403 forbidden` for operators).
- `GET /operators` and `GET /departments`: the operators and departments of the account; owner and administrator
  operators only. `GET|PUT /me/portfolio-settings`: [intangible assets](intangible-assets.md).

## Scopes

| Scope | Covers |
|---|---|
| `account:read` (always granted) / `account:write` | `GET /me`, limits, usage, profile, invoices, departments, operators; webhooks (`account:write` to manage them and the profile) |
| `catalog:read` (always granted) | catalogs and the public queries (`GET /public/works`…) |
| `works:read` / `works:write` | works, inscriptions, certificates, proofs, collections, clients |
| `assets:read` / `assets:write` | the intangible assets: assets, documents, people, events, reviews and acts, valuation, alerts, actions, the report and the search ([intangible assets](intangible-assets.md)) |
| `trademarks:read` | trademark registration files and watches, read only (also for accounts without the Intangible assets service) |
| `evidence:read` / `evidence:write` | Safe Stamper evidence: certificates, web captures, navigations, certified notifications, signed documents, credits |

`:write` includes `:read`. Missing scope: `403 insufficient_scope`. A section the account does not have:
`403 section_not_enabled`. Keys are created with full access by default; a person can restrict them per section.

## Errors of authentication

| Code | Meaning |
|---|---|
| `401 invalid_key` | no credential, an unknown key, a key of the other server, or an upload URL already used or expired |
| `401 revoked_key`, `401 expired_key` | the key was revoked or expired: ask the person for a new one |
| `401 invalid_token` | an OAuth access token that is unknown, expired or revoked: refresh it |
| `403 no_account_context` | an application token without access to an account |

## OAuth 2.1 (applications acting for other users)

For applications used by several Safe Creative users. Not needed to automate your own account: use an API key.

- **Clients** (`client_id` `scc_…`, secret `scs_…`, shown once) are requested in My account › API and must be
  **approved by Safe Creative** before they work (`invalid_client` until then). Confidential or public; public clients
  must use PKCE and cannot use `client_credentials`.
- **Authorization code + PKCE (S256 only)**: send the user to `https://www.safecreative.org/oauth/authorize` with
  `response_type=code`, `client_id`, `redirect_uri` (exactly one registered with the client), `scope` (space
  separated), `state`, `code_challenge` and `code_challenge_method=S256`. Back at the `redirect_uri`, check `state` and
  exchange the `code`:

  ```
  POST https://api.safecreative.org/v3/oauth/token
  grant_type=authorization_code&code=…&redirect_uri=…&client_id=scc_…&client_secret=scs_…&code_verifier=…
  ```
  → `access_token`, `token_type` (`Bearer`), `expires_in` (seconds), `refresh_token` and `scope`
  ([oauthToken](https://api.safecreative.org/v3/docs/en#oauthToken)).
- **Refresh**: `grant_type=refresh_token` with `refresh_token`; the refresh token **rotates**: store the new one.
- **Client credentials**: `grant_type=client_credentials`; the token acts on the client owner's account only if the
  client was approved with access to it, otherwise every operation that needs an account answers
  `403 no_account_context`.
- Client authentication: `client_id`/`client_secret` in the body (JSON or form) or HTTP Basic.
- `POST /oauth/revoke` (RFC 7009; revoking a refresh token revokes its access tokens; always `200`) and
  `POST /oauth/introspect` (RFC 7662: `active`, `scope`, `client_id`, `exp`, `sub`, `account`).
- Errors of these endpoints use the RFC 6749 shape, not the API one:
  `{ "error": "invalid_grant", "error_description": "…", "request_id": "req_…" }` with `error` one of
  `invalid_request`, `invalid_client`, `invalid_grant`, `unauthorized_client`, `unsupported_grant_type`,
  `invalid_scope`, `invalid_target`.
- **Agents and MCP clients** (no client requested in advance): discovery at
  `https://api.safecreative.org/.well-known/oauth-authorization-server` (RFC 8414; also under `/v3`); dynamic
  registration with `POST /oauth/register` (RFC 7591: `client_name`, `redirect_uris`, `token_endpoint_auth_method`
  `none` or a secret; active at once, section scopes only, no `client_credentials`, 10 per hour and IP) or the HTTPS URL
  of a client metadata document as `client_id`; `resource=https://mcp.safecreative.org/mcp` (RFC 8707) when the token
  is for the MCP server (the API then rejects it: the MCP server exchanges it, RFC 8693); every redirect back carries
  `iss` (RFC 9207). The user picks the sections on the consent page.
- When a user revokes the authorization, webhooks scoped to the client receive `oauth.grant_revoked`.

OAuth clients and tokens exist on production only for now: the sandbox accepts API keys (`sc_test_…`).
