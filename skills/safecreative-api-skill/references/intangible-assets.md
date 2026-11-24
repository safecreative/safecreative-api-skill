# Intangible assets

The portfolio of the account: trademarks, works (contents and software), trade secrets, contracts and other assets
(databases, image rights, administrative licenses), with the documents that prove each one (**slots**), the people who
take part, declared events, reviews and review acts, valuations, alerts and notices, the recommended action, the
portfolio report, the search and, read only, the trademark registration files and watches. Scopes `assets:read` /
`assets:write` (`trademarks:read` for `/trademarks/*`). Reference tags: Assets, Documents, People, Events, Review,
Valuation, Alerts, Actions, Reports, Trademark procedures, Catalog.

## Before writing

- **Plan service**: every operation except `/trademarks/*` and `/catalog/*` needs the Intangible assets service of the
  plan; without it, `403 plan_limit_reached` with `data.reason` `service_required` and `data.service` `asset_inventory`.
  Tell the person; upgrading happens on the website.
- **Visibility is the website's**: an operator without the admin role sees the assets of its departments, the ones it
  is responsible for and those with general visibility, and writes only where it has full control (`403 forbidden`).
  What the credential cannot see answers `404 not_found`, like what does not exist.
- **Dates are days** (`YYYY-MM-DD`) in the time zone of the account (`GET /me/portfolio-settings`); a future date where
  the website rejects it is `400 validation_error`. Never guess a date: ask the person.
- **Final states** (`final_state: true`: a trademark `not_in_force`, an `extinguished` secret, a revoked or ended image
  right): nothing is covered, valued or declared on them (`409 state_conflict`, `data.reason` `final_state`).
- **What spends**: sending a document to sign from a slot (`send_to_sign`), generating the identification act of a
  secret (`origin: generated`), the appraisal report (`report.upload_id`) and a review act (`POST /review-acts`) each
  spend one Evidence certification (`402 insufficient_credits`; `403 forbidden` with `data.reason` `spend_not_allowed`
  when the actor cannot spend). With a `sc_live_` key, say so and get a yes first.
- **Zero-knowledge**: where the policy of the account requires it (trade secrets, confidential works) the API never
  receives file content. Send only the name, size and the four hashes computed by [scripts/sc_hash.py](../scripts/sc_hash.py)
  (`--evidence` prints them) with `modality: zk_no_custody` and `no_custody_consent: true`, and tell the person that
  nothing is stored and nothing can be recovered. A `standard` upload there, or downloading the original of a registration
  with custody, answers `409 state_conflict` with `data.reason` `zk_required` and `data.url`: the person does it on the
  website.
- **Idempotency**: send an `Idempotency-Key` with `POST /assets`, `POST /assets/{code}/versions`,
  `POST /assets/{code}/documents`, `POST /people`, `POST /assets/{code}/participations`, `POST /assets/{code}/events`,
  `POST /review-acts`, `POST /alerts` and `POST /reports`; retry with the same key and body
  ([limits and errors](limits-and-errors.md#idempotency)).

## Catalogs (`catalog:read`)

| Operation | Gives |
|---|---|
| `GET /catalog/asset-types` ([listAssetTypes](https://api.safecreative.org/v3/docs/en#listAssetTypes)) | per type (`trademark`, `work`, `trade_secret`, `contract`, `other`): subtypes, the values of the enumerated fields of `data`, `participants.roles`, `declarable_events`, `alert_types`, `required_fields`, `versioned`, `valued` |
| `GET /catalog/asset-types/{type}/slots` | the slots of the type: `id` (English, the first part of a slot key), function, mode (`always`, `if_exists`, `per_person`), origins admitted and offered, rules |
| `GET /catalog/alert-types` | the alert types with their family, the slot that resolves them |
| `GET /catalog/nice-classes`, `GET /catalog/offices` (`kind=trademark` or `kind=work`), `GET /catalog/currencies`, `GET /catalog/time-zones` | Nice classes, offices, currencies, time zones |

Take every enum value, subtype, role and office from these catalogs or from the contract; never invent one.

## Assets

`POST /assets` ([createAsset](https://api.safecreative.org/v3/docs/en#createAsset)) creates the asset in one call:
`type`, `name`, optionally `internal_ref`, `notes`, `general_visibility`, `responsible`, `department`, the `data` of the
type (one schema per type: `AssetTrademarkData`, `AssetWorkData`, `AssetSecretData`, `AssetContractData`,
`AssetOtherData`), `holders` (registered holders or co-owners), `participations` (`person_id` + `role`; people of
`POST /people` first), `measures` (secrets), `covers` (assets a contract covers), `stamper_document` (a contract signed in
Safe Stamper), `initial_version`.

```json
{ "type": "trademark", "name": "Acme", "internal_ref": "TM-001",
  "data": { "denomination": "Acme", "trademark_type": "word", "nice_classes": [9, 42], "office": "EUIPO",
            "registration_number": "018456789", "application_date": "2021-03-15", "registration_date": "2021-09-01",
            "situation": "registered" },
  "holders": [ { "full_name": "Acme SL", "percent": 60 }, { "full_name": "Acme Labs SL", "percent": 40 } ] }
```

- `201` → the `Asset`: `code` (`IA-…`), `coverage` (`state` `no_proof|in_progress|with_proof`, `expected`, `covered`),
  `incomplete_fields`, `final_state`, `counts`, `next_action`, `declarable_events`, `data`.
- `409 conflict` with `data.reason` `duplicates` and `data.matches[]` (`code`, `name`, `type`): the account already has an
  asset that looks like the same one. Show the matches to the person; repeat with `"force": true` only if they confirm.
- `400 validation_error` with `errors[].field`: what the type requires in its state (`required_fields` of the catalog).

| Operation | Notes |
|---|---|
| `GET /assets` ([listAssets](https://api.safecreative.org/v3/docs/en#listAssets)) | filters `type`, `q`, `coverage` (`no_proof`, `in_progress`, `with_proof`, `not_needed`), `incomplete`, `to_classify`, `department`, `responsible`, `created_from`/`created_to`, `action`, `has_action`, `subtype`, `sort` (`created_at`, `name`, `-` for descending), plus the type-specific ones with their `type` (`situation`, `office`, `expiring`, `secret_state`, `without_nda`, `review_overdue`, `direction`, `signature`, `covered_asset`…) |
| `GET /assets/{code}` | the whole sheet |
| `PATCH /assets/{code}` | only the fields present, also inside `data`; `null` or `""` clears. `data.expiration_date` of a trademark **corrects** the date (the renewal alert realigns; renewing is `POST /alerts/{id}/resolve`); registry fields of a trademark with a Safe Creative registration: `409 state_conflict` `registry_locked` (`data.field`); the logo: `data.image` `{ "upload_id": … }` of a `purpose: asset_image` upload, `null` removes it |
| `DELETE /assets/{code}` | logical, no way back; `409 state_conflict` `deletion_blocked` with `data.block_reason` (`registration_in_process`, `active_watch`) |
| `GET|POST /assets/{code}/versions` | works, secrets and other assets; `identifier` unique in the asset (`409 state_conflict` `not_versioned` on trademarks and contracts) |
| `GET /assets/{code}/history` | the timeline (`event_type`, localized `text`, `details`), filter `event_type` |
| `GET|PUT /assets/{code}/ownership` | «Who owns it»: holder, registered and real holder, creators with `assignment` (`signed`, `presumed`, `none`), co-owners, agreement; `PUT` saves `registered_holder`, `holders`, `co_ownership_agreement`, `real_holder` |
| `GET /assets/search?q=` ([searchAssets](https://api.safecreative.org/v3/docs/en#searchAssets)) | assets by type, people and documents that mention the text, grouped (`group`, `page` to page inside one); at least two characters |

## Slots and documents

`GET /assets/{code}/documents` ([listAssetDocuments](https://api.safecreative.org/v3/docs/en#listAssetDocuments)): every
slot instance that applies today, with `slot` (its key), `state` (`covered`, `in_progress`, `missing`), `next_to_cover`,
`folded`, `orphan`, `generable`, `person`, `version`, the **`origins` it offers right now** and `documents[]`.

The **slot key** is the English slot `id` alone (`identification_act`, `signed_contract`), `id:<person_id>` for a
per-person slot (`nda:7f3a…`) or `id@<version_id>` for a per-version slot (`date_proof@8c1d…`). Read it from
`GET /assets/{code}/documents`; never compose one from the website names.

`POST /assets/{code}/documents` ([createAssetDocument](https://api.safecreative.org/v3/docs/en#createAssetDocument))
covers a slot: `slot`, `origin` (one of the slot's `origins`, else `400 validation_error` on `origin` with the offered
ones in `data.offered[]`) and what the origin needs. Optional `fact_date` (the day of the fact, not after today),
`issuer` (only where the slot asks for it), `nice_class` (proof of use of a trademark).

| `origin` | Body | Answer |
|---|---|---|
| `file`, `office_certificate` | `upload_id` (`purpose: asset_document`) + `modality: standard`; or `modality: zk_no_custody` + `file` `{ file_name, size, md5, sha1, sha256, sha512 }` + `no_custody_consent: true` | `201` document (`200` if that same target already covered the slot) |
| `zk_file` | only `zk_no_custody` (see above) | `201` |
| `sealed_file` | `target_code` of a certificate of `POST /evidence/files` (seal first, two steps) | `201` |
| `registered_work`, `file_registration`, `evidence_certificate`, `certified_notification`, `contract_asset`, `other_asset` | `target_code` (a resource of the account the credential sees) | `201` |
| `signed_document` | `target_code` of a signed document, **or** `send_to_sign` `{ upload_id (purpose: signed_document_pdf; none for acknowledgement:<person_id>), email, signers[] or counterparty_signer { name, email }, language }` | `201` with the document `in_progress` until the signature completes; spends one certification; `409 state_conflict` `signature_pending` |
| `generated` | nothing else; only `identification_act` of a trade secret | `202` + `Operation` `secret_act` (`result.document`: `id`, `asset_code`, `slot`, `certificate_code`); spends one certification |

- `PATCH /assets/{code}/documents/{id}`: `slot` (move), `fact_date`, `confirm_other: true`. `DELETE …/{id}` removes the
  link (the target stays). The case file of a trademark handled by Safe Creative is never moved or removed
  (`409 state_conflict` `registry_locked`).
- `GET /assets/{code}/documents/{id}/download?kind=original|certificate`: only for `target.type` `business_asset`; a
  temporary `Download`. Other targets: `GET /works/{code}/download`, `GET /evidence/certificates/{code}/download`,
  `GET /evidence/signed-documents/{code}/content` (`409 state_conflict` `not_downloadable`). ZK custody original:
  `409 state_conflict` `zk_required` with `data.url`. No original (no custody, still processing): `data.reason`
  `no_file`. Downloads are audited.

## People and participations

| Operation | Notes |
|---|---|
| `GET /people` ([listPeople](https://api.safecreative.org/v3/docs/en#listPeople)) | filters `q`, `state`, `bond`, `need` (`knows_secret`, `missing_nda_or_ack`, `missing_assignment`, `exit_pending`); each person with `status` and `recommended_action` |
| `POST /people` | `full_name`, `bond` (`employee`, `freelance_agency`, `former_partner`, `university_center`, `third_party`; never `unspecified`), `description`, `email` (where documents to sign go) |
| `GET|PATCH|DELETE /people/{id}` | `DELETE` only when nothing refers to the person (`409 conflict` `in_use`, `data.documents_only`) |
| `POST /people/{id}/deactivate` | «left the company»: `date` (not after today), `reason`, `scope` `all_secrets` (becomes `inactive`, every access revoked) or `some_secrets` + `assets[]` |
| `POST /people/{id}/reactivate` | active again; revoked accesses are not given back |
| `GET|POST /assets/{code}/participations` | `person_id` + `role` (`knows`, `developed`, `author`, `assignor`, `covered`, `appears`; the roles of the type in the catalog); `200` if already there; `409 state_conflict` `single_person` |
| `DELETE /assets/{code}/participations/{id}` | removes the row; documents stay as orphans |
| `POST /assets/{code}/participations/{id}/revoke-access` | only `knows` (`409 state_conflict` `not_revocable`); optional `date`; opens the exit protocol |

## Declared events

`POST /assets/{code}/events` ([declareAssetEvent](https://api.safecreative.org/v3/docs/en#declareAssetEvent)): `type`,
`declared_date` (not after today, except `sale_or_merger`) and `data` with the fields of that type (one schema per type
in the contract, `NewDeclaredEvent`; unknown keys are rejected). Which types an asset offers now: `declarable_events` of
`GET /assets/{code}` (`409 state_conflict` `not_offered_in_state` otherwise). The answer carries what the event
`opened` (slots, alerts, actions).

| Asset type | `type` (and `data`) |
|---|---|
| trademark | `stopped_using`, `resumed_using` |
| work | `new_version` (`identifier`), `published` (`country`) |
| trade_secret | `new_version`, `disclosed_to_third_party` (`person_id` or `to`, `what`, `add_as_knower` **required with `person_id`**: ask the person, never assume), `incident` (`description`) |
| contract | `notice_sent` (`form`), `change_of_control`, `contract_terminated` (`situation` `terminated|terminated_surviving`, `terms_given`, `confidentiality_months`, `non_compete_months`, `audit_months`, `stock_months`) |
| other | `new_version`, `substantial_investment` (`nature`, `version_identifier`), `consent_revoked`, `sale_or_merger` (`third_party`), `license_extended` (`new_end`, `note`) |

`GET /assets/{code}/events` and `GET /events` (filters `asset`, `asset_type`, `type`, `from`, `to`) list them. A
declaration is never edited or deleted.

## Review and review acts

- `POST /assets/{code}/review` ([markAssetReviewed](https://api.safecreative.org/v3/docs/en#markAssetReviewed)): «I have
  reviewed it», optional `date`; the only writer of `last_review_at`.
- `POST /review-acts` ([createReviewAct](https://api.safecreative.org/v3/docs/en#createReviewAct)): `202` + `Operation`
  `review_act` (`result.review_act`: `id`, `act_date`, `certificate_code`, `asset_count`, `reviewed_count`,
  `unreviewed_count`); `scope` `account` or `own` (an operator restricted to departments may only ask `own`:
  `403 forbidden`). Spends one certification. `GET /review-acts`, `GET /review-acts/{id}`,
  `GET /review-acts/{id}/download` (temporary `Download` of the sealed PDF).

## Valuation and portfolio settings

- `GET /assets/{code}/valuation`: `currency`, `default` (`kind`, `id`), `estimated` (at most one), `appraised[]`.
- `PUT /assets/{code}/valuation/estimated`: `min_amount`, `max_amount` (equal for one figure), `purpose` (`management`,
  `accounting`, `tax`, `judicial`, `transaction`, `guarantee`), `valuation_date` (not in the future), `valued_by`,
  `method`, `revaluation_alert`, `as_default`. `DELETE` removes it.
- `PUT /assets/{code}/valuation/appraised`: the same plus `limitations`, `report_date`, optional `id` (change that
  one) and `report` `{ "upload_id": "upl_…" }` of a `purpose: evidence_file` upload, certified by Safe Stamper right away
  (one credit). `DELETE …/appraised?id=` (the latest without `id`).
- `PUT /assets/{code}/valuation/default`: `{ "kind": "estimated" | "appraised", "id" }`.
- Contracts carry no valuation (`409 state_conflict` `not_valued`); final states are not valued (`final_state`).
- `GET|PUT /me/portfolio-settings`: `currency` (ISO 4217; with live valuations, `confirm_currency_change: true` or
  `409 state_conflict` `valuations_exist`; nothing is converted) and `time_zone` (a zone id; `null` = the country's).
  Owner only.

## Alerts and notices

`GET /alerts` ([listAlerts](https://api.safecreative.org/v3/docs/en#listAlerts)): `open`, `in_progress` and `expired`
by default, nearest `due_date` first; filters `state`, `type`, `family`, `asset`, `asset_type`, `due_from`, `due_to`,
`has_due_date`, `responsible`, `pending_decision`, `sort`. Each `Alert`: localized `title` and `consequence`,
`due_date_editable`, `resolve_slot`, `notices[]` (`days_before`, `enabled`, `sent_at`), `recipients[]`, `finding`
(watch findings), `can_reopen`, resolution or discard data.

| Operation | Notes |
|---|---|
| `POST /alerts` | only `type` `custom` (free alert) or `milestone`: `asset`, `title`, `due_date`, `responsible`, `notes`, `consequence` (custom), `recurrence_months`; every other type is computed by the templates |
| `GET /alerts/{id}`, `PATCH /alerts/{id}` | `state` (`open`/`in_progress`), `notes`, `responsible`, `enabled` (`false` disables), `notices[]`, `recipients[]`; `due_date` and `recurrence_months` only when `due_date_editable` (`409 state_conflict` `date_not_editable`); decided alert: `409 state_conflict` `final_state` |
| `DELETE /alerts/{id}` | free alerts only (`409 state_conflict` `not_deletable`: switch computed ones off with `enabled: false`) |
| `POST /alerts/{id}/resolve` | `document_id` (with evidence) or `note`, `date` (not after today), `close_recurrence`; a trademark `renewal` also needs `new_expiration_date` (later than the due date and today): renewing is this, not `PATCH /assets/{code}` |
| `POST /alerts/{id}/discard` | `reason` required: the conscious decision to let the deadline go |
| `POST /alerts/{id}/reopen` | back to `open` (`409 state_conflict` `not_reopenable`) |
| `GET /alerts/{id}/notices` | the notices sent (`kind` `sent`, `superseded`, `applied_past_window`) |
| `GET|PUT /alerts/settings` | owner and administrators: `rows[]` (`type`, `enabled`, `days_before[]`, `recipients[]`: `asset_responsible`, `holder_email` or an operator `code`), `apply_to_open`, `reset` |

Webhooks: `asset.alert.created` (`data.alert`) and `asset.alert.notice` (`data.alert`, `data.notice`), see
[webhooks](webhooks.md).

## Recommended action

- `GET /assets/{code}/actions` ([getAssetAction](https://api.safecreative.org/v3/docs/en#getAssetAction)): the stored
  `AssetAction` (`key`, `level` 1–5, `cost` `free|included|service`, `text`, `why`, `secondary[]`, `missing_fields[]`,
  `context`, `dismissable`, `dismissed[]`, `computed_at`). Never recomputed on reading: nightly and after each change.
- `GET /actions`: the attention list of the account, most urgent first, with `counts[]` by key; filters `type`, `key`.
- `POST /assets/{code}/actions/{key}/dismiss` («does not apply»; body `{ "slot": … }` for `slot_cover`; `400` on
  actions that ask for key data or the main proof) and `DELETE /assets/{code}/actions/{key}/dismiss` (`slot` query
  for `slot_cover`).

## Portfolio report

`POST /reports` ([createPortfolioReport](https://api.safecreative.org/v3/docs/en#createPortfolioReport)): options
`include_values`, `valuation_mode` (`default`, `estimated`, `appraised`), `detail_appraised`, `include_traceability`,
`include_contract_matrix`, `language`, `filters` (`coverage`, `incomplete`, `q`, `created_from`, `created_to`,
`department`). Always `202` + `Operation` `portfolio_report`; when `done`, `result.report` has `file_name`, `day`,
`included_assets`, `expires_at` and `download` (issued afresh on each read of the operation while the file exists). No
email is sent. Hand the download to the person only when they ask for the file.

## Trademark procedures (read only, `trademarks:read`)

Also for accounts without the Intangible assets service. Requesting a registration, answering the viability study,
chatting with the agent and contracting a watch happen on the website.

| Operation | Gives |
|---|---|
| `GET /trademarks/registrations` ([listTrademarkRegistrations](https://api.safecreative.org/v3/docs/en#listTrademarkRegistrations)) | filters `state`, `asset`, `q`; summaries with `attention_needed` |
| `GET /trademarks/registrations/{code}` | the file: sign, office, `state`, dates, `owners[]`, `classes[]`, `documents[]`, `events[]`, `procedures[]` |
| `GET /trademarks/registrations/{code}/documents/{id}/download` | temporary `Download` of a document of the file |
| `GET /trademarks/watches` | the watches (`mark`, `type`, `scope`, `classes`, `from_date`, `to_date`, derived `status` `pending_activation|active|expiring|expired`, `findings`); filters `asset`, `status` |
| `GET /trademarks/watches/{id}/reports` | the validated findings: similar sign, owners, database, `risk_level`, the `market_watch` `alert`, the `opposition` procedure |

## `data.reason` of the section

| HTTP code | `data.reason` |
|---|---|
| `409 conflict` | `duplicates` (with `data.matches[]`; `force: true` to create anyway), `in_use` (deleting a person) |
| `409 state_conflict` | `final_state`, `registry_locked` (`data.field`), `zk_required` (`data.url`), `deletion_blocked` (`data.block_reason`), `not_versioned`, `not_offered_in_state`, `signature_pending`, `previous_period`, `single_person`, `not_revocable`, `not_reopenable`, `not_downloadable`, `no_file`, `not_deletable`, `date_not_editable`, `not_valued`, `valuations_exist` |
| `400 validation_error` | `errors[].field: origin` with `data.offered[]` (an origin the slot does not offer); `errors[].field: recipients` (a disabled or unknown operator) |
| `402 insufficient_credits` | `credits` (sending to sign, the appraisal report, the acts) |
| `403 forbidden` | `spend_not_allowed` (the actor cannot spend the account's credits) |
| `403 plan_limit_reached` | `service_required` with `data.service` `asset_inventory` |

## Sandbox

The whole section works on the sandbox with your own data; what is sealed in Safe Stamper runs in test mode and spends
nothing ([sandbox](sandbox.md)). Magic values of the section (the table with every value is in [sandbox](sandbox.md)):
`POST /assets` with a `name` that starts with `sandbox-quota-exceeded` answers `403 plan_limit_reached`, and with
`sandbox-duplicates` the `409 conflict` of duplicates (`force: true` creates it); on `POST /assets/{code}/documents` an
upload whose file name starts with `sandbox-insufficient-credits` (in `send_to_sign`) answers `402 insufficient_credits`
and one that starts with `sandbox-zk-required` (`modality: standard`) the `409 state_conflict` of `zk_required`; the same
file-name prefix on the report of `PUT /assets/{code}/valuation/appraised` answers `402 insufficient_credits`;
`POST /alerts` with a `title` that starts with `sandbox-notice-sent` records a notice as sent at once (`asset.alert.notice`
right after `asset.alert.created`); and `POST /reports` with a `filters.q` that starts with `sandbox-report-failed`
answers `202` with the operation already `failed` (`portfolio_report_failed`). `POST /review-acts`, `origin: generated`
and the download of a registration document take no free input and have no magic value.
