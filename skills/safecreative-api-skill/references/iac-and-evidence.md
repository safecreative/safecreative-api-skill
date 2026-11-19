# Evidence, and the Intangible assets (planned)

The API covers three sections of Safe Creative. **Intellectual Property** (works, collections, clients, public
queries), **Evidence** (Safe Stamper) and the common part (account, catalogs, uploads, operations, webhooks, OAuth) are
available. The **Intangible assets** section is published in the contract as planned (`x-sc-status: planned`): its operations
answer `501 not_implemented` until it arrives.

## Evidence (Safe Stamper)

Scopes `evidence:read` / `evidence:write`. A certificate proves that a file, a web page, a notification or a signature
existed, was sent or was made at a moment; it does not prove that its content is true. Creating one consumes Evidence
credits (`402 insufficient_credits` with `data.reason` `credits` or `storage`; the `evidence` block of `GET /me/plan` says how
many are left). Safe Stamper down: `503 upstream_unavailable` with `Retry-After`.

| What | Operations |
|---|---|
| File certificate by hashes (the file never leaves your systems) | `POST /evidence/files` with `hashes` ([certifyFile](https://api.safecreative.org/v3/docs/en#certifyFile)); `python3 scripts/sc_hash.py --evidence FILE` prints the body |
| File certificate with the file kept by Safe Stamper | upload with `purpose: evidence_file` ([uploads](uploads-and-operations.md)), then `POST /evidence/files` with `upload_id` |
| What every certificate type shares | `GET /evidence/certificates` (filters `type`, `tag`, `department`, `created_from`, `created_to`, `q`, `api_key_id`, `client_id`), `GET|PATCH|DELETE /evidence/certificates/{code}`, `…/download?format=pdf|nom151|blockchain`, `…/content` |
| Web capture | `POST /evidence/web-captures` → `202` + `Operation` `web_capture` (its `id` is the `job`); `GET /evidence/web-captures/{job}`; daily captures (`schedule`), `GET …/scheduled`, `DELETE …/scheduled/{schedule_id}`; proxies `GET …/proxies`, `PUT …/proxies/preferred` |
| Certified navigation | `POST /evidence/navigations` → `launch_url` (a credential: hand it only to the person who will browse, before `expires_at`) |
| Certified notification (email or SMS) | `POST /evidence/notifications`, `GET|PATCH|DELETE …/{code}`, `…/resend`, `…/close`, `…/certificate`, `…/attachment`, `…/certificate/download` |
| Document for signature | `POST /evidence/signed-documents` (from an `upload_id` with `purpose: signed_document_pdf`; `submit: true` sends it → `pending`), `GET|PATCH …/{code}`, `…/submit` (optionally with `signature_positions`: per signer, page or `all`, box in millimetres from the top-left corner, rotation 0/90/180/270), `…/close`, `…/content`, `…/certificate/download`, signatures (`PATCH|DELETE …/signatures/{signature_code}`, `POST …/resend`) |
| Account | `GET /evidence/tags` (credits: the `evidence` block of `GET /me/plan`) |

Notes:

- `POST /evidence/files`, `/notifications` and `/signed-documents` answer `201` with the resource, or `202` with an
  `Operation` (`file_certificate`, `notification`, `signed_document`) when Safe Stamper needs more time. Send an
  `Idempotency-Key` with them and with `POST /evidence/web-captures`: a retry never certifies or sends twice.
- `type=file` lists file certificates with and without the file kept; `type=hash` only the hash-only ones.
- Follow-ups arrive as webhooks ([webhooks](webhooks.md)): `evidence.web_capture.completed|failed`,
  `evidence.notification.*`, `evidence.signed_document.*`, `evidence.mail.*`, `evidence.certificate.created`,
  `evidence.credits.warning|exhausted`.
- Certificate PDFs and kept files are temporary `Download`s; do not print or share them unless asked.
- On the sandbox Evidence runs in Safe Stamper's test mode ([sandbox](sandbox.md)): no credits, no probative value,
  no SMS, mail to third parties only to the account holder.

## Intangible assets (planned)

Scopes `assets:read` / `assets:write`, `trademarks:read`: assets, their documents and holders, people, alerts,
reviews, valuation, reports, AI ingestion of documents, trademark procedures (read only). In the contract today:
`GET /assets` ([listAssets](https://api.safecreative.org/v3/docs/en#listAssets)), the upload purposes `asset_document`
and `ingest_document` and the operation kinds `report`, `review_act`, `ingest_analysis`. Do not call planned operations
in production code and do not invent their fields: check `https://api.safecreative.org/v3/openapi.yaml` (or the
changelog, `https://api.safecreative.org/v3/docs/en/changelog`).
