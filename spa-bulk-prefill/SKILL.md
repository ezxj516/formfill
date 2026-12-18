---
name: spa-bulk-prefill
description: Bulk-prefill form drafts in a logged-in SPA/legacy web platform through its own REST API, from source documents. Use when asked to batch-enter or prefill records (projects, contracts, bids, applications), test an entry workflow at scale, or automate a web system that has no public API.
---

# SPA Bulk Prefill

Turn source documents into **reviewable drafts** in an internal web platform, without a public API and without clicking every field. The agent reverse-engineers the platform's own REST endpoints from its front-end bundle, authenticates with the user's live session, and writes drafts through the same endpoints the UI uses. A human reviews and submits.

**Hard boundaries** (do not negotiate away):

- Write **drafts only** (`ifSaveWorkflow:false` / save mode). Never trigger final submit or start approval workflows unless the user explicitly confirms the platform has no approval flow and wants submission.
- Never print tokens, cookies, ID numbers, or password hashes in the final answer. Keep them in temp files and delete when done.
- Report every created record ID and every placeholder value; the human owns the final check.
- Pace writes. Gateways often answer rapid POSTs with HTML 404; treat that as a signal to wait, not to hammer.

## Flow

### 1. Read the manual and source documents first

Extract the business flow (which forms, in what order), required fields, and per-record values. Build a normalized `contracts_data`-style structure before touching the network.

- PDFs: `pypdf` works without external tools; check for garbled CID fonts and mark unreadable fields as `待核实` instead of inventing them.
- Spreadsheets: try the sheet tooling first; if a sandbox blocks local `.xlsx`, read-only `openpyxl` is an acceptable fallback (tell the user).
- Zip archives with Chinese filenames: decode names as `cp437 → gbk` before extracting.
- **Names**: when the user says “use the filename”, copy the **full stem** (extension removed, including any codes and suffixes). Confirm before “cleaning” anything.

Done when every record has a value for every required field, with gaps marked as placeholders.

### 2. Recon the API from the front-end

Read `references/recon-and-auth.md` for the detailed technique. Summary:

1. Fetch the page and its JS bundles; collect `/api_v1/...` style paths and the request helper.
2. Find the request helper's base URL, auth header, and query params (`app_id`, etc.).
3. Get a live token from the user's browser session (cookie/session store, or the OAuth/SSO exchange the app performs).
4. Confirm with one harmless GET that the token works.

Done when a read-only business endpoint returns real JSON with the user's token.

### 3. Learn the form contract before writing

Read `references/form-config-and-save.md`. For each target form:

1. `GET /api_v1/form/{formKey}/config` → fields, required flags, widget types, dictionaries, events.
2. Resolve dictionaries and cascades through their endpoints.
3. **Copy formats from an existing record** (`getProjectById`-style read endpoint). Internal systems store labels in some cascade columns and IDs in others; guessing fails.
4. Identify the save endpoint and payload shape. Usually `POST /api_v1/form/business` with `mainFormDataMap`, `subFormData` (JSON string of subform arrays), `filesList`, `ifSaveWorkflow:false`.

Done when you can explain, for one form, where every required value comes from and its exact stored format.

### 4. Pilot one record end-to-end

Create one complete draft chain (all forms for one source record). Read it back with whatever read endpoint exists. Fix formats before scaling.

- Attachments: upload via the file endpoint, attach the returned object with its `xtype`. **Each form needs its own upload** — a file consumed by one form cannot be reused by another.
- Updates: to change a field on a record that already has attachments, send `filesList: []`; existing files are preserved. Sending full existing file objects back throws `SaveDataCmd`-style exceptions.
- If a submit/approval path fails, check whether the workflow model is enabled and whether the user is in its starter list before blaming the data.

Done when the pilot record reads back with the values you intended, including attachment list.

### 5. Batch with a ledger and a patient retry

Loop over the remaining records; write each created ID to a JSON ledger immediately so a crash resumes cleanly.

- Sleep 1.5–3 s between writes. On an HTML 404 from the gateway, sleep 20 s and retry up to 3–4 times; do not loop tightly.
- If a step already has an ID in the ledger, skip it. Re-running a “save with empty id” creates duplicates.
- Verify at the end: count records per form, read back attachments (`GET /api_v1/files?parentId=…&xtype=…`), spot-check project records.

Done when the ledger shows all records × all forms with IDs and verification reads succeed.

### 6. Hand off for human review

Produce a table of IDs plus a checklist of things the human must check: placeholders, tentative classifications, dates computed from durations, and any stale/duplicate records from failed attempts. Do not click final submit.

## Pitfalls

- **Wrong workflow path**: a form may have an enabled process for one subsidiary and none for another. “Save” is the correct path when no approval flow exists.
- **404 is not missing endpoint**: an endpoint that just worked may return nginx HTML 404 under burst load; wait and retry.
- **Cascade value format differs per column**: project sector stored `生态地质` (label) while a region cascade stored comma-joined path IDs. Always read a real record.
- **Accidental writes**: dictionary/item endpoints can create records on POST. Use only documented read shapes; delete anything you created by mistake.
- **Sensitive temp files**: delete token/response files after the run.

## References

- `references/recon-and-auth.md` — bundle scanning, session token recovery, SSO exchange, request headers.
- `references/form-config-and-save.md` — config schema, payload examples, subforms, attachments, workflow checks.
- `references/case-study.md` — a sanitized end-to-end run with the concrete failure modes above.
- `scripts/scan_spa_endpoints.py` — download a SPA's bundles and list API paths.
