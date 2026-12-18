# Case study (sanitized)

A Chinese geological institute tested a group-level “project management integrated platform” (Vue SPA, `/api_v1/` REST) by entering 9 real contracts through 4 forms: bid authorization → project creation → revenue contract review → revenue contract entry. A fifth form (bid result registration) was skipped because the business used “direct signing”.

## What worked

- Token: SSO ticket recovered from the browser session file, exchanged at `POST /api_v1/api/loginOAuth` for a 5-hour JWT.
- Form config: `GET /api/v1/form/{formKey}/config` gave required fields, dictionaries, and hidden columns.
- Writes: `POST /api/v1/form/business` with `ifSaveWorkflow:false` saved drafts for every form.
- Attachments: upload each PDF to `/api/v1/files/temp`, pass with `xtype:FILE`.
- Result: 9 contracts × 4 forms = 36 draft records, all read back and verified.

## Failure modes met

| Symptom | Cause | Fix |
|---|---|---|
| `SaveDataCmd` exception on contract review | user not in workflow model `authList`, model `enable=0`; subsidiary had no approval flow | use save mode (`ifSaveWorkflow:false`) |
| `SaveDataCmd` on contract entry | same uploaded file reused from the review form | upload a fresh copy per form |
| `SaveDataCmd` when renaming | existing file objects passed back in `filesList` | send `filesList: []` on update |
| HTML 404 from nginx on `form/business` | burst rate limit | pause 20–60 s, retry slowly |
| `Expected BEGIN_ARRAY but was BEGIN_OBJECT` | `subFormData` sent as `{}` | send JSON string of an array `"[]"` |
| `系统修改数据异常` on project save | cascade value sent as path IDs instead of the stored label | copy format from an existing record |

## Naming rule from the client

The reviewer asked that project and contract names equal the source **filename including its code prefix** (e.g. `SYS-2026-55 …`). “Copy the filename” was literal — suffixes like `(1)` and amounts embedded in the filename were kept. Confirm before cleaning filenames.

## Human-in-the-loop output

A markdown ledger with one row per contract and the four record IDs, plus a checklist: placeholder contacts, unreadable PDF fields, tentative “strategic emerging industry” classifications, dates derived from durations, and stale records from early failed attempts.
