# Form config and save

## Read the form definition

```
GET /api_v1/form/{formKey}/config
```

Returns `data.forms[0]` with `tableName`, `formColumns`, `queryColumns`, `events`. Each column carries:

- `columnName`, `title`, `require` (required flag), `hidden`
- `widgetType`: `input`, `select`, `select-dic`, `select-date`, `cascade`, `open-form`, `file`, `sub-form`, `number-permil`, …
- `attr`: dictionary code, cascade URL pair, or referenced formKey
- `sourceType` / `sourceAttr`: constants such as `current-user-uid`, `current-sub-company-name`, `main-form-data`, `rule-compute`

Hidden columns (`hidden:1`) still matter: `PRINCIPAL_ID_`, `DEPART_UID_`, `SUB_COMPANY_NAME_` etc. are often required by the server.

## Resolve dictionaries and cascades

```
GET /api_v1/dic/{code}/items          → [{value,name}, …]
GET /api_v1/business/project/searchBusinessSector   → [{id, fullPath, pathIds, leaf}]
```

Watch the stored format: in one real system a sector cascade stored only the **label** (`生态地质`) while a region cascade stored **comma-joined path IDs**. Always inspect one existing record through its read endpoint (e.g. `GET /api_v1/business/project/getProjectById?id=…`) before writing.

## Save payload

```
POST /api_v1/form/business
{
  "id": "", "businessKey": "",
  "currentUserUid": "...", "currentUserName": "...", "currentUserId": "...",
  "formKey": "t_xxx", "sqlTableName": "t_xxx",
  "ifSaveWorkflow": false,
  "mainFormDataMap": { ...fields... },
  "subFormData": "[]",
  "filesList": [], "deleteFilesList": []
}
→ {"status":200,"data":{"id":"<new id>"}}
```

- **Draft**: `ifSaveWorkflow:false`. This is also the “submit” path when the subsidiary has no approval process.
- **Workflow submit**: `ifSaveWorkflow:true` plus `procDefId`, `procName`, `activities:[{selected:true,…}]` from `POST /api/v1/wf/execution`. Only do this when the user confirms approvals are wanted.
- Before submitting, check `/api_v1/wf/model?formKey=…`: `enable=1` and the user in `authList`. A disabled model or absent user produces `SaveDataCmd` exceptions that look like data errors.

## Subforms

`subFormData` is a JSON **string** of an array:

```json
[{"subFormTable":"t_contract_plan","subFormForeignKey":"PARENT_UID_",
  "data":"[{\"NAME_\":\"进度款\",\"PROPORTION_\":100,\"PLAN_DATE_\":\"2027-01-29\",\"AMOUNT_\":15000}]"}]
```

Find columns from the subform `config` embedded in the parent column (`config.queryColumns`), or `GET /api_v1/form/{subFormKey}/config` when available.

## Attachments

1. Upload: `POST /api_v1/files/temp?access_token=…` multipart field `file` → `{id, fileName, suffix, size, …}`.
2. Add `"xtype":"FILE"` and pass `filesList:[fileObj]` on the save call.
3. **One upload per form.** A file consumed by one record cannot be reused by another form; re-upload the same PDF for the second form.
4. **Update without touching files**: send `filesList: []`; existing attachments stay. Re-sending full existing file objects can trigger engine exceptions.
5. Verify: `GET /api_v1/files?parentId=<recordId>&xtype=FILE`.

## Verification endpoints

- Files: `GET /api_v1/files?parentId=…&xtype=FILE`
- Project: `GET /api_v1/business/project/getProjectById?id=…`
- Workflow list: `GET /api_v1/wf/apply?assignee=<userUid>`
- List endpoints (`/api_v1/form/data_list`) may fail with SQL view errors unrelated to your data; fall back to per-record reads.
