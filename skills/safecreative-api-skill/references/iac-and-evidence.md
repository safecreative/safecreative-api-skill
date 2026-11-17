# Asset portfolio and Evidence (planned)

The API covers three sections of Safe Creative. Today the **Intellectual Property** section (works, collections,
clients, public queries) and the common part (account, catalogs, uploads, operations, webhooks, OAuth) are available.
The other two are published in the contract as **planned** (`x-sc-status: planned`): their operations answer
`501 not_implemented` until they arrive, and their shape may still change.

| Section | Scopes | What it will cover | In the contract today |
|---|---|---|---|
| **Intellectual Asset Compliance** (the asset portfolio) | `assets:read` / `assets:write`, `trademarks:read` | assets, their documents and holders, people, alerts, reviews, valuation, reports, AI ingestion of documents; trademark procedures read only | `GET /assets` ([listAssets](https://api.safecreative.org/v3/docs#listAssets)); upload purposes `asset_document` and `ingest_document`; operation kinds `report`, `review_act`, `ingest_analysis` |
| **Evidence** (Safe Stamper) | `evidence:read` / `evidence:write` | file and hash-only certificates, web captures, certified notifications and email, signed documents | `POST /evidence/files` ([certifyFile](https://api.safecreative.org/v3/docs#certifyFile)); upload purposes `evidence_file`, `signed_document_pdf`, `notification_attachment` (their content goes straight to Safe Stamper with `method: POST`); operation kinds `web_capture`, `file_certificate`, `signed_document`, `notification`, `bulk_download`; the `evidence.*` webhook types; the sandbox scenario `sandbox-insufficient-credits` |

What to do meanwhile:

- Do not call planned operations in production code, and do not invent their fields: check
  `https://api.safecreative.org/v3/openapi.yaml` (or the changelog, `https://api.safecreative.org/v3/docs/changelog`)
  for when they become available.
- `GET /me` lists in `sections` the sections enabled for the account (`iac`, `evidence`), and `GET /me/plan` shows the
  Evidence credits when the account has them.
- A hash-only Evidence certificate will take the fingerprints of the file (`file_name`, `size`, `sha256`, `sha1`):
  [scripts/sc_hash.py](../scripts/sc_hash.py) `--json` prints exactly those.
- Evidence certificates will consume Evidence credits (`402 insufficient_credits`); on the sandbox they will be free
  and without probative value.
