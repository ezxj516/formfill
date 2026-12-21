# 表单配置与保存

## 读取表单定义

```
GET /api_v1/form/{formKey}/config
```

返回的 `data.forms[0]` 含 `tableName`、`formColumns`、`queryColumns`、`events`。每个字段列带：

- `columnName`、`title`、`require`（必填）、`hidden`
- `widgetType`：`input`、`select`、`select-dic`、`select-date`、`cascade`、`open-form`、`file`、`sub-form`、`number-permil` 等
- `attr`：字典编码、级联接口对，或引用的 formKey
- `sourceType` / `sourceAttr`：`current-user-uid`、`current-sub-company-name`、`main-form-data`、`rule-compute` 等常量

隐藏列（`hidden:1`）同样重要：`PRINCIPAL_ID_`、`DEPART_UID_`、`SUB_COMPANY_NAME_` 等往往被服务端要求。

## 解析字典和级联

```
GET /api_v1/dic/{code}/items          → [{value,name}, …]
GET /api_v1/business/project/searchBusinessSector   → [{id, fullPath, pathIds, leaf}]
```

注意存储格式差异：某真实系统里板块级联存的是**名称**（`生态地质`），行政区划级联存的却是**逗号拼接的路径 ID**。写入前一定用读接口看一条已有记录（如 `GET /api_v1/business/project/getProjectById?id=…`）。

## 保存请求体

```
POST /api_v1/form/business
{
  "id": "", "businessKey": "",
  "currentUserUid": "...", "currentUserName": "...", "currentUserId": "...",
  "formKey": "t_xxx", "sqlTableName": "t_xxx",
  "ifSaveWorkflow": false,
  "mainFormDataMap": { ...字段... },
  "subFormData": "[]",
  "filesList": [], "deleteFilesList": []
}
→ {"status":200,"data":{"id":"<新 id>"}}
```

- **草稿**：`ifSaveWorkflow:false`。子公司没有审批流程时，这就是「提交」路径。
- **流程提交**：`ifSaveWorkflow:true`，并带上 `POST /api_v1/wf/execution` 返回的 `procDefId`、流程名和 `activities:[{selected:true,…}]`。仅当用户确认需要审批时才用。
- 提交前查 `/api_v1/wf/model?formKey=…`：需 `enable=1` 且用户在 `authList` 中。模型停用或用户不在名单会抛 `SaveDataCmd` 异常，看起来像数据错误。

## 子表

`subFormData` 是数组的 JSON **字符串**：

```json
[{"subFormTable":"t_contract_plan","subFormForeignKey":"PARENT_UID_",
  "data":"[{\"NAME_\":\"进度款\",\"PROPORTION_\":100,\"PLAN_DATE_\":\"2027-01-29\",\"AMOUNT_\":15000}]"}]
```

子表列定义在父表单列内嵌的 `config.queryColumns` 里，或者用 `GET /api_v1/form/{subFormKey}/config` 获取。

## 附件

1. 上传：`POST /api_v1/files/temp?access_token=…`，multipart 字段 `file` → `{id, fileName, suffix, size, …}`。
2. 加上 `"xtype":"FILE"`，保存时传 `filesList:[fileObj]`。
3. **每张表单各传一次**。一张记录消费过的文件不能给另一张表单复用；同一份 PDF 第二张表单要重新上传。
4. **更新时不碰附件**：传 `filesList: []`，原附件保留。把已有文件对象原样回传可能触发引擎异常。
5. 校验：`GET /api_v1/files?parentId=<记录ID>&xtype=FILE`。

## 校验接口

- 附件：`GET /api_v1/files?parentId=…&xtype=FILE`
- 项目：`GET /api_v1/business/project/getProjectById?id=…`
- 流程列表：`GET /api_v1/wf/apply?assignee=<userUid>`
- 列表接口（`/api_v1/form/data_list`）可能因 SQL 视图报错而与数据无关；改用单条读取回查。
