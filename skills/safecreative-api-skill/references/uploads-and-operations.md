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
every few seconds: `state` goes `waiting_content` → `processing` → `ready` (or `failed`, with `error`, or `expired`;
an Evidence upload already used by an operation is `consumed`).
Once `ready`, check that its `sha1` is the SHA-1 of your file ([scripts/sc_hash.py](../scripts/sc_hash.py)) and
reference the `upload_id` **once, within 24 hours**, from the operation of its purpose. Only the account that
created the upload sees it.

| `purpose` | Referenced by |
|---|---|
| `work_file` | `POST /works` (`file.upload_id`) |
| `work_thumbnail` | `PUT /works/{code}/thumbnail` |
| `work_attachment` | `POST /works/{code}/attachments` |
| `creative_piece` | `POST /works/{code}/pieces` (`upload_id`; a piece of the creative process, [works](works.md#creative-process-pieces-and-authors-notes)) |
| `collection_image` | `PUT /collections/{code}/image` |
| `client_image` | `PUT /clients/{client_id}/image` |
| `asset_document` | `POST /assets/{code}/documents` (`upload_id`, origins `file` and `office_certificate`), the certificate of an official registration in `POST /assets` ([intangible assets](intangible-assets.md)) |
| `asset_image` | the logo of a trademark asset: `data.image.upload_id` in `POST /assets` and `PATCH /assets/{code}` (an image, up to 10 MB) |
| `evidence_file` | `POST /evidence/files` (`upload_id`): the file is kept by Safe Stamper |
| `signed_document_pdf` | `POST /evidence/signed-documents` (`upload_id`) |
| `notification_attachment` | `POST /evidence/notifications` (`attachments`) |

The Evidence purposes go straight to Safe Stamper: `upload_url` is a signed Safe Stamper URL, `method` is `POST` and the
body is `multipart/form-data` with the file in `file_field` and nothing else. The flow does not change: the upload stays
`waiting_content` until the file reaches Safe Stamper, then `ready`.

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
| `proof` | `POST /works/{code}/proofs/registration`, `POST /works/{code}/proofs/creative-process` | `proof`, `work_code`, `proof_id`, `language`, `expires_at` (when the package is deleted) and `download` (`download_url`, `expires_at`, `file_name`: a signed URL issued afresh on each read while the package exists) |
| `ai_request` | `POST /works/{code}/ai-requests` | `result.ai_request`: `id`, `work_code`, `state` |
| `file_certificate` | `POST /evidence/files` | `result.certificate`: `code`, `state` |
| `web_capture` | `POST /evidence/web-captures` (the `id` is the `job` of `GET /evidence/web-captures/{job}`) | `result.web_capture` (`job`, `state`) and `result.certificate` (`code`, `type`, `temporary`) |
| `notification` | `POST /evidence/notifications` | `result.notification`: `code`, `state` |
| `signed_document` | `POST /evidence/signed-documents` | `result.signed_document`: `code`, `state` |
| `portfolio_report` | `POST /reports` | `result.report`: `file_name`, `day`, `requested_by`, `included_assets`, `expires_at`, `download` (issued afresh on each read while the file exists) |
| `review_act` | `POST /review-acts` | `result.review_act`: `id`, `act_date`, `certificate_code`, `asset_count`, `reviewed_count`, `unreviewed_count` |
| `secret_act` | `POST /assets/{code}/documents` with `origin: generated` | `result.document`: `id`, `asset_code`, `slot`, `certificate_code` |

A failed operation carries `error.code`: `url_fetch_failed` (the file could not be fetched, or the account already
registered the same content), `proof_failed`, `ai_request_failed`, `ai_request_cancelled`, `file_certificate_failed`,
`web_capture_failed`, `notification_failed`, `signed_document_failed`, `portfolio_report_failed`, `review_act_failed`,
`secret_act_failed`, and for the acts also `insufficient_credits` (no certifications left; nothing was sealed) and
`access_denied` (the actor can no longer do it).

## Downloads

Files are never returned inline. A `Download` is
`{ "download_url": "…", "expires_at": "…", "file_name": "…", "size": … }`: a signed URL valid until `expires_at`
(about one hour for originals and certificates, and for a proof package too: read the operation or the proof again
for a new one), fetched **without**
`Authorization` (it may point to `GET /downloads/{token}` or to the storage). When it expires,
ask the API again for a new one.

A download URL is a credential to the file: do not print, log or share it unless the person asked for the file or
the link, and do not fetch it unless the person wants the file.
