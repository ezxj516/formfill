# 固定流程：中煤总局项目管理一体化平台（已跑通版）

适用前提：Vue SPA，接口前缀 `/api_v1/`，表单保存走 `POST /api_v1/form/business`，支持 `ifSaveWorkflow:false` 直接存草稿。以下为 9 份合同实测跑通的固定顺序与字段映射，换一批合同时直接套用。

## 顺序（直签模式，无审批流）

| 步 | 表单 | formKey | 表名 | 说明 |
|---|---|---|---|---|
| 1 | 投标授权 | `t_bid_commission_apply_v2` | `t_bid_commission_apply` | 投标方式=直签（无需投标），附件必传 |
| 2 | 投标结果登记 | `t_bid_result_v3` | `t_bid_result` | **跳过**（直签无需登记） |
| 3 | 项目创建 | `t_project_create` | `wx_project` | 名称=文件名，板块/战新按实际填 |
| 4 | 收入合同评审 | `t_contract_review3` | `t_contract_review` | 附件必传，不走流程 |
| 5 | 收入合同录入 | `t_contract1` | `t_contract` | 收款计划 100%，附件必传 |

固定命名规则：**项目名称、合同名称一律等于源文件名主干**（去 `.pdf`，保留编码前缀及文件名里的后缀）。涉及的字段：投标授权 `PROJ_NAME2_`；项目创建 `XMMC_`、`BID_RESULT_`；合同评审 `MAIN_CONTRACT_NAME_`、`SUBJECT_`、`PROJ_NAME_`；合同录入再加 `CONTRACT_SUBJECT_MATTER_`。

## 字段映射

### 1. 投标授权（m1）

| 字段 | 值 |
|---|---|
| `IS_SELECT_` | `否` |
| `PROJ_NAME2_` | 文件名 |
| `BID_METHOD_` | `直签（无需投标）` |
| `BID_PROJ_TYPE_` | `专项技术服务类项目（如检测检验、环评、安评、能评、等保测评、审计服务、技术鉴定、地理信息、地质勘查）` |
| `APPLY_UNIT_` / `APPLY_UNIT2_` | 当前实施单位（`current-sub-company-name`）；**两个字段须同时传**，否则 `type=5` 事件会把 `APPLY_UNIT_` 覆写为空 |
| `APPLY_UNIT_ID_` / `APPLY_UNIT_ID2_` | 当前实施单位 UID（`subCompany.id`，可选但建议传，与 `APPLY_UNIT2_` 配套供 `type=5` 事件使用） |
| `APPLY_DEPARTMENT_` / `APPLY_DEPARTMENT_ID_` | 当前部门名称 / 部门 UID（`current-depart-name` / `current-depart-uid`） |
| `SUBJECT_` | 文件名（与 `PROJ_NAME2_` 同值） |
| `DEADLINE_DATE_` | 合同截止日期 |
| `CREATE_NAME_` / `APPLY_DATE_` | 当前用户 / 合同签订日期 |
| `AUTHORIZEDD_ID_` / `_LABEL_` | 分管领导 UID / 姓名 |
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
| `BID_RESULT_ID_` | 第 1 步投标授权新建返回的 `ID_`（关联前序记录） |
| `PROJ_CATEGORY_` | `技术服务项目` |
| `PROJ_TYPE_` | 产业板块二级名称（如 `生态地质`） |
| `COST_` | 合同金额（元） |
| `OWNER_` | 甲方名称 |
| `IS_ABROAD_` | `否` |
| `INCOME_CONFIRM_METHOD_` | `02`（字典值：`01`=时段法，`02`=时点法） |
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
| `REVIEW_UNIT_` | 实施单位名称（`current-sub-company-name`） |
| `MAIN_CONTRACT_SORT_` | `主合同` |
| `MAIN_CONTRACT_NAME_` / `SUBJECT_` / `PROJ_NAME_` | 文件名 |
| `PROJ_UID_` | **草稿阶段留空（严禁预填！）**——`project-info_ht` 选择器用 `NOT EXISTS (SELECT 1 FROM t_contract_review WHERE PROJ_UID_=a.ID_ ...)` 过滤且不区分草稿/已审，预填会导致项目提交后下游「选不到」；待人工提交项目后再在页面「选择项目」带入 |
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
| `PARTY_B_` / `PARTY_B_UID_` / `PARTY_B_RESP_` / `PARTY_B_TEL_` / `EMAIL2_` | 乙方（实施单位）/ 乙方客户 ID（由 `t_contract_review3` 的 `type=1` 初始化事件 `/api_v1/form/api/{apiId}/data` 自动查得）/ 经办人 / 电话 / 邮箱 |
| `START_DATE_` / `END_DATE_` / `CONTRACT_SCHEDULE_` | 开工 / 完工日期 / 工期天数 `(完工-开工).days + 1` |
| `PROJ_TYPE_` / `NATURE_CONTRACT_FUNDS_` | 同项目创建 |
| `INDUSTRY_CLASSIFICATION_` | 所属行业编码（仅评审/录入有，项目创建无此字段） |
| `IS_FIGHT_AGAINST_` | `是` / `否` |
| `filesList` | 对应合同 PDF（**单独再传一次**） |

### 4. 收入合同录入（m5）

在 m4 基础上增加/改名：

| 字段 | 值 |
|---|---|
| `PROJ_UID_` | **草稿阶段留空（严禁预填！）**——预填会同时触发两个锁：① 项目创建列表「删除」按钮条件 `[合同数]<1`（`COUNT(t_contract.PROJ_UID_)` 不区分草稿/已审）立刻失效，导致项目没法删；② 合同录入「选择项目」(`t_expenses_contract_info_wx_project`) 过滤 `NOT EXISTS (SELECT 1 FROM t_contract WHERE PROJ_UID_=RES.ID_ ...)` 导致项目选不到 |
| `PARTY_B_UID_` | **必填**（用于 `t_contract1` 的 `type=2` 编号 SQL 查 `t_base_customer_info.SN_` 作为 `SRHT` 单位编码；缺失会退化为 `000000000`） |
| `EXECUTABLE_AMOUNT_` | 当年可执行金额 = 合同金额（必填） |
| `PERFORMANCE_STATUS_` | `正常履约` |
| `CONTRACT_SUBJECT_MATTER_` | 文件名 |
| `SIGN_DATE_` | 合同签订日期 |
| `CONTRACT_SCHEDULE_` | 开工至完工天数 `(完工-开工).days + 1`（按平台公式含首尾） |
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
# 先从 GET /api_v1/form/{FORM_KEY}/config 读取:
#   formId     = cfg["data"]["id"]
#   formInfoId = cfg["data"]["forms"][0]["id"]
#   tableName  = cfg["data"]["forms"][0]["tableName"]
#   title      = cfg["data"]["forms"][0]["title"]
body = {
  "id": "", "businessKey": "",
  "currentUserUid": UID, "currentUserName": NAME, "currentUserId": LOGIN_ID,
  "formKey": FORM_KEY,
  "formId": FORM_ID,          # 必填！缺省会导致 type=2（生成编号）和 type=5 事件不执行
  "formInfoId": FORM_INFO_ID, # 必填！后端凭 (formId, formInfoId) 匹配表单 SQL 事件
  "sqlTableName": TABLE,
  "title": FORM_TITLE,
  "subject": SUBJECT,
  "ifSaveWorkflow": False,
  "mainFormDataMap": m,
  "subFormData": json.dumps(sub, ensure_ascii=False),   # 主表无子表传 "[]"
  "filesList": [upload_obj] if need_file else [],
  "deleteFilesList": []
}
POST {HOST}/api_v1/form/business?_n=1&app_id=01
```

> **为什么必须传 `formId` 和 `formInfoId`**：
> 客户信息、投标授权（`t_bid_commission_apply_v2`）走顶层 `formCode` 自动编号（仅依赖 `formKey`）；而项目创建（`t_project_create` → `XMBH_`）、合同评审（`t_contract_review3` → `DOCUMENT_NUMBER_`）、合同录入（`t_contract1` → `SN1_`）**没有 `formCode`**，编号完全由后端 `events` 中 **`type=2`（新增保存后）SQL 事件**生成。漏传 `formId`/`formInfoId` 时新增不会触发 `type=2`，记录落库后无编号，此后在页面里编辑提交走的是更新路径，`type=2` 永远不会再触发，只能删掉重录。

- 上传：`POST {HOST}/api_v1/files/temp?access_token=…`（multipart `file`），返回对象加 `"xtype":"FILE"` 放进 `filesList`。
- **每张要附件的表单各自上传一次**（`auth`、`review`、`contract` 三步各自独立上传）；同一文件对象不能复用。
- **更新已有记录**：`id` 与 `businessKey` 都填记录 ID，`filesList: []` 保留原附件。
- 响应 `status:200` 取 `data.id` 后立即把 ID 写入台账，再调 `POST /api_v1/form/data` 回读对应编号（`SN_` / `XMBH_` / `DOCUMENT_NUMBER_` / `SN1_`）。确认非空后写入编号并继续。回读失败或编号为空时保留 ID，停止当前合同。

## 批量执行顺序

对每份合同：上传附件 → 保存授权（回读 `SN_`）→ 保存项目（带 `BID_RESULT_ID_`，回读 `XMBH_`）→ 上传附件 → 保存评审（带 `PARTY_B_UID_`，**不预填 `PROJ_UID_`**，回读 `DOCUMENT_NUMBER_`）→ 上传附件 → 保存录入（带 `PARTY_B_UID_`，**不预填 `PROJ_UID_`**，回读 `SN1_`）。每步间隔 1.5–3 秒。查询遇网关 404 可间隔 20 秒重试，最多 4 次。新增请求禁止自动重发。

### 断点续跑与查重

- 固定使用同一份本地台账、账户和合同编码。脚本独占台账并通过原子替换保存，无法防止其他台账或其他客户端同时写入。
- ID 和编号均齐全才跳过。仅缺编号时按原 ID 补读，不上传、不新增。
- 缺 ID 时在上传前按表单分页查询 `/api_v1/form/data_list`，核对完整名称。仅有一个候选且详情中的甲方、金额、日期和单位或关联字段一致时，才恢复 ID。列表需返回整数 `total` 和可识别的记录数组，每行含 ID 和对应名称字段。分页异常、多个候选或详情不符均停止当前合同。
- 发现候选或即将发出新增请求时，先写入 `_pending`。收到或核实 ID 后才清除。若超时、断网或返回结果缺 ID，即使续跑查不到记录也不重发。请保留台账并核对平台记录及当前账号可见范围。若始终无法确认，需人工排查，切勿直接删除标记后重跑。
- 旧台账不一定保留过往请求的痕迹。可在原命令上加 `--reconcile-only`，通过平台查询补全本地台账，不上传或新增。该模式仍会联网。若有合同未完成，脚本返回退出码 1。
- 在仓库根目录运行 `python3 -m unittest discover -s tests` 可离线验证，无需账号、令牌或真实附件。

## 人工复核与提交顺序

草稿落库后由人工按顺序在页面逐环节复核并点击**「提交」**（点「保存」不会把审批状态改为 `已审 / -5`，下游选择器要求上游 `PROC_STATUS_='-5'`）：

1. 投标授权：复核后点「提交」→ 状态变为 `已审 / 中标`；
2. 项目创建：复核后点「提交」→ 状态变为 `已审 / 未开工项目`（注：未提交前可删；一旦点「提交」成 `已审`，普通账号不能直接删除，需管理员先「反核销」）；
3. 合同评审：打开草稿，点击「选择项目」选中刚提交的已审项目带入关联，再点「提交」；
4. 合同录入：打开草稿，点击「选择合同评审 / 选择项目」带入关联，再点「提交」。

> **提醒**：切勿沿用他人的 `config.json`，`user.depart_uid`、`user.sub_company_uid`、`user.sub_company_name` 必须从当前登录账号返回重新生成。

## 收尾核对

1. 台账：所有合同 × 4 张表单的记录 ID 与自动编号（`SN_`、`XMBH_`、`DOCUMENT_NUMBER_`、`SN1_`）全部齐全非空。
2. 附件：`GET /api_v1/files?parentId=<记录ID>&xtype=FILE` 确认授权、评审、录入每条至少 1 个文件。
3. 项目与编号：`POST /api_v1/form/data`（或 `GET /api_v1/business/project/getProjectById?id=<项目ID>`）确认编号、名称/甲方/金额/板块正确，且合同录入 `SN1_` 含真实单位编码而非 `000000000`。
4. 人工复核清单：占位联系人电话邮箱、PDF 识别不了的甲方、暂定战新分类、按工期推算的日期、失败尝试留下的旧记录与重复草稿。
5. 不点最终提交；由人核对后提交。
