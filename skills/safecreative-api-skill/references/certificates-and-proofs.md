# Certificates and proofs

All of them need a `registered` work: before that they answer `409 state_conflict` with `data.reason`
`not_registered`. Reading them (`GET`) needs `works:read`; generating one (`POST`: a new signed PDF, or a proof package
built in the background) needs `works:write`. Some need a service of the plan, as on the website: the creative process
certificate (`work_workshop`), the inscription and rights certificates (`work_certificate`), the registration proof
(`registration_proof`) and the creative process proof (`work_workshop`); without it, `403 plan_limit_reached` with
`data.reason` `service_required` and `data.service`. The language is the `lang` query parameter (`en`, `es`), else
`Accept-Language`, else English. They are delivered as temporary downloads (see
[downloads](uploads-and-operations.md#downloads)): give the person the file or the link only when they asked for it.

## Composed certificates: `GET` = latest, `POST` = new

| Certificate | `GET` (latest) | `POST` (new) |
|---|---|---|
| Registration (license and holders) | `GET /works/{code}/certificates/registration` ([getRegistrationCertificate](https://api.safecreative.org/v3/docs/en#getRegistrationCertificate)) | `POST /works/{code}/certificates/registration` ([createRegistrationCertificate](https://api.safecreative.org/v3/docs/en#createRegistrationCertificate)) |
| Creative process (the certified dossier of all the pieces of the work; needs pieces: `no_creative_pieces`; query `wording` `without_ai` (default) or `with_ai`, and `GET` returns the latest of that wording; `Certificate.wording`) | `GET /works/{code}/certificates/creative-process` | `POST /works/{code}/certificates/creative-process` |
| Blockchain anchoring (`no_blockchain_registration` until anchored) | `GET /works/{code}/certificates/blockchain` | `POST /works/{code}/certificates/blockchain` |
| Certified publication (only the account that published: `not_publication_owner`) | `GET /works/{code}/certificates/publication` | `POST /works/{code}/certificates/publication` |

- `GET` returns the **latest** certificate generated for the work, account and language; only the first `GET`
  generates one, so repeating it returns the same `certificate_id` and PDF. It does not reflect later changes of the
  work.
- `POST` generates a **new** certificate with the current data (`201`) and from then on it is the one `GET` returns.
  Earlier certificates stay valid. Use it after changing the license or the holders, not on every read.
- Both answer a `Certificate`:

```json
{
  "certificate_id": "2611133345870-Xa7k2P",
  "generated_at": "2026-11-16T09:30:00Z",
  "language": "es",
  "download": { "download_url": "https://…", "expires_at": "2026-11-16T10:30:00Z", "file_name": "certificate_registration_2611133345870.pdf" }
}
```

`certificate_id` is printed on the PDF and anyone can verify it on the Safe Creative website.

## Original certificates of the registration: `inscription` and `rights`

These are the certificates made when the work (or the inscription) was registered, not new ones: every call returns
the same PDF, as a `Download` (no `certificate_id` wrapper).

- `GET /works/{code}/certificates/inscription` ([getInscriptionCertificate](https://api.safecreative.org/v3/docs/en#getInscriptionCertificate)).
  Right after registering it may still be in the making: `409 state_conflict` with `certificate_not_available`; retry
  later or wait for the `work.certificate_ready` webhook. Asked in a language it is not kept in, it is generated once in
  that language and kept.
- `GET /works/{code}/certificates/rights` lists the account's inscriptions on the work with `available` (whether the
  rights certificate exists); `GET /works/{code}/certificates/rights/{inscription_id}` downloads one
  (`certificate_not_available` while `available` is `false`).

`503 upstream_unavailable` on any certificate means it could not be generated now: retry after `Retry-After`.

## Proof packages (ZIP): an operation with a download

A proof package bundles certificates, evidence and guides of a registered work. The API never sends it by email: the
download arrives in the operation.

1. `POST /works/{code}/proofs/registration` ([requestRegistrationProof](https://api.safecreative.org/v3/docs/en#requestRegistrationProof))
   or `POST /works/{code}/proofs/creative-process` (needs pieces on the work: [works](works.md#creative-process-pieces-and-authors-notes); the ZIP carries every piece with its timestamps and the dossier without AI information), with no body (`works:write`).
   Answer: `202` with an `Operation` of kind `proof`, `running`.
2. Follow the operation (a few minutes; longer while timestamps are pending) or wait for `operation.completed`.
   When it is `done`, `result.download` is a signed URL of the ZIP valid about one hour, issued afresh on each read of
   the operation while the package exists; `result.proof_id`, `result.language`, `result.expires_at` (when the package
   is deleted). It fails with `error.code` `proof_failed`.
3. Afterwards `GET /works/{code}/proofs/registration` (or `GET /works/{code}/proofs/creative-process`) returns the
   latest `Proof` in that language (`proof_id`, `generated_at`, `expires_at`, `language`, and a new signed `download`
   each time) while the package lasts. With none, or once it has expired, `404 not_found` with `data.reason` `no_proof`
   or `expired`: request a new one.

Do not request a new proof on every read: `GET` the latest first (it only needs `works:read`).
