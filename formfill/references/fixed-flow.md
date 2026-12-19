# 固定流程：中煤总局项目管理一体化平台（已跑通版）

适用前提：Vue SPA，接口前缀 `/api_v1/`，表单保存走 `POST /api/v1/form/business`，支持 `ifSaveWorkflow:false` 直接存草稿。以下为 9 份合同实测跑通的固定顺序与字段映射，换一批合同时直接套用。

## 顺序（直签模式，无审批流；试行阶段全程草稿、不提交）

| 步 | 表单 | formKey | 表名 | 说明 |
|---|---|---|---|---|
| 0a | 客户信息核对/新增 | 需侦察 | 需侦察 | 按甲方名称搜索；命中选中该甲方，未命中用天眼查资料新建**客户草稿**（不提交） |
| 0b | 财务项目判定 | — | — | 按合同名称在财务项目信息搜索；命中则跳过投标授权，改走项目补录 |
| 1 | 投标授权 | `t_bid_commission_apply_v2` | `t_bid_commission_apply` | 投标方式=直签（无需投标），附件必传；**财务项目命中时跳过** |
| 2 | 投标结果登记 | `t_bid_result_v3` | `t_bid_result` | **跳过**（直签无需登记） |
| 3 | 项目创建 | `t_project_create` | `wx_project` | 名称=文件名，板块/战新按实际填；**财务项目命中时改为项目补录** |
| 3' | 项目补录 | 需侦察 | 通常 `wx_project` | 项目名称=财务项目名称、财务项目编号=项目编号，其余同项目创建（不提交） |
| 4 | 收入合同评审 | `t_contract_review3` | `t_contract_review` | 附件必传，不走流程 |
| 5 | 收入合同录入 | `t_contract1` | `t_contract` | 收款计划 100%，附件必传 |

步骤 0a/0b/3' 的字段映射、占位项与侦察方法见 `references/customer-and-supplement.md`。

固定命名规则：**未命中财务项目时**，项目名称、合同名称一律等于源文件名主干（去 `.pdf`，保留编码前缀及文件名里的后缀）。涉及的字段：投标授权 `PROJ_NAME2_`；项目创建 `XMMC_`、`BID_RESULT_`；合同评审 `MAIN_CONTRACT_NAME_`、`SUBJECT_`、`PROJ_NAME_`；合同录入再加 `CONTRACT_SUBJECT_MATTER_`。**命中财务项目时**，项目名称改用财务项目名称（见 3'）。

## 字段映射

### 1. 投标授权（m1）

| 字段 | 值 |
|---|---|
| `IS_SELECT_` | `否` |
| `PROJ_NAME2_` | 文件名 |
| `BID_METHOD_` | `直签（无需投标）` |
| `BID_PROJ_TYPE_` | `专项技术服务类项目（如检测检验、环评、安评、能评、等保测评、审计服务、技术鉴定、地理信息、地质勘查）` |
| `APPLY_UNIT_` | 当前实施单位（`current-sub-company-name`） |
| `APPLY_DEPARTMENT_` | 当前部门（`current-depart-name`） |
| `DEADLINE_DATE_` | 合同截止日期 |
| `CREATE_NAME_` / `APPLY_DATE_` | 当前用户 / 合同签订日期 |
| `AUTHORIZEDD_ID_` / `_LABEL_` | 被授权人：UID 取 `config.auth.supervisor_uid`（填甘钰文的 UID）；姓名固定为 `甘钰文`（脚本常量 `AUTHORIZED_NAME`），所有合同一致 |
| `IS_OVERSEAS_PROJECTS_` | `0` |
| `PRESETS_AMOUNT2_` | 合同金额（元） |
| `CURRENCY_` | `人民币` |
| `CATEGORY_` | 产业板块二级名称（如 `生态地质`） |
| `PERFORMANCE_BOND_` / `BID_BOND_` | `无` / `0` |
| `UNIT_NAME_` | 甲方名称 |
| `PRESETS_START_DATE_` | 合同签订日期 |
| `LOCATION_SSQ_` | 省/市/县（斜杠分隔） |
| `filesList` | 对应合同 PDF（`xtype:"FILE"`） |

### 2. 项目创建（m3）

| 字段 | 值 |
|---|---|
| `PRINCIPAL_ID_` / `PRINCIPAL_NAME_` / `CREATE_NAME_` | 当前用户 UID / 姓名 / 姓名 |
| `DEPART_UID_` / `SUB_COMPANY_NAME_` | 当前部门 / 实施单位 |
| `XMMC_` / `BID_RESULT_` | 文件名 |
| `PROJ_CATEGORY_` | `技术服务项目` |
| `PROJ_TYPE_` | 产业板块二级名称（如 `生态地质`） |
| `COST_` | 合同金额（元） |
| `OWNER_` | 甲方名称 |
| `IS_ABROAD_` | `否` |
| `INCOME_CONFIRM_METHOD_` | `时点法` |
| `PROJECT_TYPE_` | `projectType0`（通用项目） |
| `PLAN_START_DATE_` / `PLAN_END_DATE_` | 开工 / 竣工日期 |
| `IS_WELFARE_PROJ_` / `IS_BUILD_PROJ_` | `否` / `否` |
| `IS_FIGHT_AGAINST_` | `是` / `否` |
| `FIGHT_AGAINS_TYPE_` | 战新叶子名称（如 `010203土壤污染治理与修复服务`、`020101检测服务`、`020203固体矿产地质勘查`）或 `03非战新产业` |
| `IS_INVESTMENT_` / `IS_RESEARCH_` / `IS_BUSSINESS_INVESTMENT_` / `IS_PRODUCT_SCHEDULE_` | 均 `否` |
| `PROGRESS_` | `0` |
| `NATURE_CONTRACT_FUNDS_` | 资金来源（如 `地方财政资金`、`国有企业`、`民营企业`） |

### 3. 收入合同评审（m4）

| 字段 | 值 |
|---|---|
| `MAIN_CONTRACT_SORT_` | `主合同` |
| `MAIN_CONTRACT_NAME_` / `SUBJECT_` / `PROJ_NAME_` | 文件名 |
| `PRICE_CONTRACT_TYPE_` | `1`（总价） |
| `CONTRACT_AMOUNT_` / `CURRENCY_AMOUNT_` | 合同金额（元） |
| `GUARANTEE_METHOD_` | `无` |
| `CURRENCY_` | `人民币` |
| `AMOUNT_LYJ_PERCENT_` / `AMOUNT_LYJ_` | `0` / `0` |
| `RETENTION_MONEY_PERCENT_` / `RETENTION_MONEY_` | `0` / `0` |
| `CONTRACT_TYPE_` | `新签合同` |
| `HTTYPE_` | `技术服务` |
| `IS_ABROAD_` | `否` |
| `ADDR_NAME_` | 省,市,县 |
| `TAX_RATE_INSTRUCTIONS` | 说明文本（测试可写按合同约定开票） |
| `PARTY_A_` / `PARTY_A_RESP_` / `PARTY_A_TEL_` / `EMAIL1_` | 甲方 / 联系人 / 电话 / 邮箱（缺省用占位并在清单标出） |
| `PARTY_B_` / `PARTY_B_RESP_` / `PARTY_B_TEL_` / `EMAIL2_` | 乙方（实施单位）/ 经办人 / 电话 / 邮箱 |
| `START_DATE_` / `END_DATE_` | 开工 / 完工日期 |
| `PROJ_TYPE_` / `NATURE_CONTRACT_FUNDS_` / `INDUSTRY_CLASSIFICATION_` | 同项目创建 |
| `IS_FIGHT_AGAINST_` | `是` / `否` |
| `filesList` | 对应合同 PDF（**单独再传一次**） |

### 4. 收入合同录入（m5）

在 m4 基础上增加/改名：

| 字段 | 值 |
|---|---|
| `EXECUTABLE_AMOUNT_` | 当年可执行金额 = 合同金额（必填） |
| `PERFORMANCE_STATUS_` | `正常履约` |
| `CONTRACT_SUBJECT_MATTER_` | 文件名 |
| `SIGN_DATE_` | 合同签订日期 |
| `CONTRACT_SCHEDULE_` | 开工至完工天数（日期差） |
| `IS_FIGHT_AGAINST__` | 注意是**双下划线**：`是` / `否` |
| `IS_COONRDINATION_ISSUES_` | `否` |
| `SUB_COMPANY_NAME_` / `LOCI_SOLUTIONIS_` | 实施单位 / 签订地 |
| `filesList` | 对应合同 PDF（**再单独传一次**） |
| `subFormData` | 见下 |

收款计划子表固定一行 100%：

```json
[{"subFormTable":"t_contract_plan","subFormForeignKey":"PARENT_UID_",
  "data":"[{\"NAME_\":\"进度款\",\"PROPORTION_\":100,\"PLAN_DATE_\":\"<合同截止日>\",\"AMOUNT_\":<合同金额>,\"CONTENT_\":\"测试预填，一次性收款\"}]"}]
```

## 保存调用

```python
body = {
  "id": "", "businessKey": "",
  "currentUserUid": UID, "currentUserName": NAME, "currentUserId": LOGIN_ID,
  "formKey": FORM_KEY, "sqlTableName": TABLE,
  "ifSaveWorkflow": False,
  "mainFormDataMap": m,
  "subFormData": json.dumps(sub, ensure_ascii=False),   # 主表无子表传 "[]"
  "filesList": [upload_obj] if need_file else [],
  "deleteFilesList": []
}
POST {HOST}/api/v1/form/business?_n=1&app_id=01
```

- 上传：`POST {HOST}/api/v1/files/temp?access_token=…`（multipart `file`），返回对象加 `"xtype":"FILE"` 放进 `filesList`。
- **每张要附件的表单各自上传一次**；同一文件对象不能复用。
- **更新已有记录**：`id` 与 `businessKey` 都填记录 ID，`filesList: []` 保留原附件。
- 响应 `status:200` 取 `data.id` 立即写入台账 JSON。

## 批量执行顺序

对每份合同：客户信息核对/新增 → 财务项目判定 →（正常：上传附件 → 保存授权 → 保存项目；命中财务项目：保存项目补录）→ 保存评审 → 保存录入（评审/录入各自重新上传附件）。每步间隔 1.5-3 秒；遇 nginx HTML 404 等 20 秒重试，最多 4 次；台账里已有 ID 的步骤跳过。全部保存均为草稿 `ifSaveWorkflow:false`。

## 收尾核对

1. 台账：每份合同按路径齐全——正常路径 客户+授权+项目+评审+录入；补录路径 客户+项目补录+评审+录入。
2. 附件：`GET /api_v1/files?parentId=<记录ID>&xtype=FILE` 每条至少 1 个文件。
3. 客户：新建的客户草稿 ID、天眼查未能补全的占位字段；命中已有客户并已在投标登记选中的甲方。
4. 项目：`GET /api_v1/business/project/getProjectById?id=<项目ID>` 名称/甲方/金额/板块正确；补录记录的项目名称=财务项目名称、财务项目编号=项目编号。
5. 人工复核清单：占位联系人电话邮箱、PDF 识别不了的甲方、暂定战新分类、按工期推算的日期、走补录跳过授权的项目、失败尝试留下的旧记录与重复草稿。
6. 不点最终提交；由人核对后手动提交。
