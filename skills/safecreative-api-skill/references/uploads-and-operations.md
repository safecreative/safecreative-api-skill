# Uploads and asynchronous operations

## Uploads in two steps

Files never travel inside an API call: they are uploaded first and referenced by `upload_id`.
[scripts/sc_upload.py](../scripts/sc_upload.py) does the three steps and prints the `upload_id`.

**1. Create the upload** — `POST /uploads` ([createUpload](https://api.safecreative.org/v3/docs/en#createUpload)):

```json
{ "file_name": "song.mp3", "size": 4718592, "content_type": "audio/mpeg", "purpose": "work_file" }
```

`201`:

```json
{
  "upload_id": "upl_7Hq2mXc9LwP4",
  "purpose": "work_file",
  "state": "waiting_content",
  "upload_url": "https://upload01.safecreative.org/v3/uploads/upl_7Hq2mXc9LwP4/content",
  "method": "PUT",
  "max_size": 2097152000,
  "expires_at": "2026-11-13T10:15:00Z"
}
```

`size` must be the exact size in bytes. Errors: `413 payload_too_large` (`data.max_size`),
`415 unsupported_media_type` (type not accepted for the `purpose`), `403 insufficient_scope` (it needs the write scope
of the section of the `purpose`), `501 not_implemented` (a `purpose` not available yet).

**2. Send the content** to `upload_url` **exactly as given** (it may carry signed query parameters), **without
`Authorization`**: the single-use URL is the credential. With `method: PUT`, the raw bytes with `Content-Length`
([putUploadContent](https://api.safecreative.org/v3/docs/en#putUploadContent)); with `method: POST`, a
`multipart/form-data` body with the file in `file_field` and nothing else. The upload server is outside the CDN and
accepts large files up to `max_size`. The content must arrive within one hour of step 1 and the URL works once
(`401 invalid_key` afterwards). Answer: `{ "upload_id": "…", "state": "processing", "sha1": "…", "size": … }`.

**3. Wait until ready** — poll `GET /uploads/{upload_id}` ([getUpload](https://api.safecreative.org/v3/docs/en#getUpload))
every few seconds: `state` goes `waiting_content` → `processing` → `ready` (or `failed`, with `error`, or `expired`).
Once `ready`, check that its `sha1` is the SHA-1 of your file ([scripts/sc_hash.py](../scripts/sc_hash.py)) and
reference the `upload_id` **once, within 24 hours**, from the operation of its purpose. Only the account that
created the upload sees it.

| `purpose` | Referenced by |
|---|---|
| `work_file` | `POST /works` (`file.upload_id`) |
| `work_thumbnail` | `PUT /works/{code}/thumbnail` |
| `work_attachment` | `POST /works/{code}/attachments` |
| `collection_image` | `PUT /collections/{code}/image` |
| `client_image` | `PUT /clients/{client_id}/image` |
| `asset_document`, `ingest_document` | the asset portfolio (planned) |
| `evidence_file`, `signed_document_pdf`, `notification_attachment` | Evidence (planned; the content goes straight to Safe Stamper, `method: POST`) |

An upload referenced by an operation of another purpose is rejected with `409`.

## Asynchronous operations

Heavy work answers `202` with an `Operation`:

```json
{ "id": "op_Vb81kQz3RtYp", "kind": "url_fetch", "status": "pending", "created_at": "2026-11-13T09:20:00Z" }
```

Follow it with `GET /operations/{operation_id}` ([getOperation](https://api.safecreative.org/v3/docs/en#getOperation))
every few seconds (`python3 scripts/sc_api.py wait-operation op_…`), or subscribe a webhook to `operation.completed`
and `operation.failed` ([webhooks](webhooks.md)). `status` is `pending` or `running` (it changes), then `done` or
`failed` (final). Operations are kept for 48 hours and only the account that started one sees it.

`result` by `kind`:

| `kind` | Started by | `result` when `done` |
|---|---|---|
| `url_fetch` | `POST /works` with `file.url` | `result.work`: `code` and `state` of the work |
| `proof` | `POST /works/{code}/proofs/registration`, `POST /works/{code}/proofs/creative-process` | `proof`, `work_code`, `proof_id`, `language`, `email` (only if also emailed) and `download` (`download_url`, `expires_at`, `file_name`) |
| `ai_request` | `POST /works/{code}/ai-requests` | `result.ai_request`: `id`, `work_code`, `state` |

A failed operation carries `error.code`: `url_fetch_failed` (the file could not be fetched, or the account already
registered the same content) or `proof_failed`. Other kinds in the contract (`web_capture`, `file_certificate`,
`signed_document`, `notification`, `bulk_download`, `report`, `review_act`, `ingest_analysis`) belong to sections
that are planned.

## Downloads

Files are never returned inline. A `Download` is
`{ "download_url": "…", "expires_at": "…", "file_name": "…", "size": … }`: a signed URL valid until `expires_at`
(about one hour for originals and certificates; a proof package lasts until the proof expires), fetched **without**
`Authorization` (it may point to `GET /downloads/{token}` or to the storage). When it expires,
ask the API again for a new one.

A download URL is a credential to the file: do not print, log or share it unless the person asked for the file or
the link, and do not fetch it unless the person wants the file.
