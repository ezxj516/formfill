# 客户信息与项目补录（试行新增环节）

> 硬性前提：这两个环节与主流程一样，**只写草稿，绝不提交**。脚本里所有保存均为
> `ifSaveWorkflow:false`，不调用 `/wf/execution`，不点最终提交。填好后由人工在平台复核并手动提交。

适用平台：中煤总局项目管理一体化平台（Vue SPA，`/api_v1/`，`POST /api/v1/form/business` 保存草稿）。
以下内容中的接口路径、formKey、表名、字段名凡标「需侦察」的，都要按本文件「侦察清单」确认后再填进
`config.json`，不要凭猜测写入。

## 环节 A：客户信息核对 / 新增

业务位置：首页 → 客商管理 → 客户管理 → 客户信息。

### 逻辑

1. 按合同甲方名称（`contracts.json` 的 `owner`）调用客户搜索接口。
2. **命中**：记录客户 ID 与名称，写进台账 `customer`；投标授权保存时在 `UNIT_UID_`（可配置
   `forms.auth.customerIdField`）里带上该客户 ID，即「返回投标登记页面选中该甲方」。
3. **未命中**：新建一条**客户草稿**——在客户信息表单点「新增」对应的保存调用，字段来自天眼查，
   `ifSaveWorkflow:false`，不提交。台账 `customer` 记下草稿 ID，供复核清单列出。

### 天眼查资料来源

Agent 用已连接的天眼查能力按甲方名称查询，把结果写入该合同的 `customer_info`：

| customer_info 键 | 含义 | 默认映射到客户表单字段 |
|---|---|---|
| `credit_code` | 统一社会信用代码 | `CREDIT_CODE_` |
| `legal_representative` | 法定代表人 | `LEGAL_PERSON_` |
| `registered_capital` | 注册资本 | `REG_CAPITAL_` |
| `establish_date` | 成立日期 | `ESTABLISH_DATE_` |
| `registered_address` | 注册地址 | `REG_ADDRESS_` |
| `enterprise_type` | 企业类型 | `ENTERPRISE_TYPE_` |
| `business_status` | 经营状态 | `BUSINESS_STATUS_` |

映射可在 `config.json` 的 `forms.customer.fieldMap` 覆盖。客户名称写入 `nameField`（默认
`CUSTOMER_NAME_`）。查不到的字段填占位 `待天眼查核实`，并在复核清单标出——不要编造工商信息。

## 环节 B：财务项目判定 → 项目补录

业务位置：系统对接列表监控 → 财务数据 → 财务项目信息；项目管理 → 项目补录。

### 逻辑

1. 按合同名称（`contracts.json` 的 `name`）调用财务项目搜索接口。
2. **命中**：走项目补录分支，**跳过投标授权**；台账 `path=supplement`。
   - 新建项目补录草稿：`formKey`/`table` 取 `forms.projectSupplement`（需侦察）。
   - 字段覆盖规则（其余字段与「项目创建」完全一致，直接复用 m3）：
     - `项目名称`（默认 `XMMC_`） = **财务项目名称**
     - 财务项目名称字段（默认 `FIN_PROJ_NAME_`） = 财务项目名称
     - 财务项目编号字段（默认 `FIN_PROJ_CODE_`） = **项目编号**
   - 不提交。
3. **未命中**：走原流程——投标授权 → 项目创建 → 合同评审 → 合同录入，均为草稿。

### 字段覆盖示例

财务项目命中返回 `{name: "财务项目A", code: "CW-2026-001"}` 时，项目补录草稿：

```
XMMC_           = 财务项目A        # 项目名称 = 财务项目名称
FIN_PROJ_NAME_  = 财务项目A
FIN_PROJ_CODE_  = CW-2026-001      # 财务项目编号 = 项目编号
OWNER_ / COST_ / PLAN_START_DATE_ / ... 同项目创建
```

## 侦察清单（首次接入某平台必做）

1. 用 `scripts/scan_spa_endpoints.py` 下载 SPA 分块，找客户信息与财务项目信息的搜索接口，
   填入 `endpoints.customer_search` / `endpoints.finance_project_search`。
2. `GET /api_v1/form/{客户formKey}/config`、`GET /api_v1/form/{项目补录formKey}/config`
   确认字段 `columnName`、`require`、`widgetType`，据此修正 `forms.*` 的 nameField / codeField / idField。
3. 各平台读取一条已有客户和已有项目补录记录，确认级联列存名称还是 ID。
4. 确认搜索请求的查询参数名（是 `name` 还是 `keyword` 等），修正 `searchParam`。
5. 先用 `--dry-run` 导出全部草稿字段人工核对，确认无误再去掉该参数实际写入草稿。

## 台账与续跑

`ledger.json` 每条合同记录：`customer`、`customer_name`、`path`（`supplement`/`normal`），
以及各步骤草稿 ID（`supplement` 或 `auth`+`proj`、`review`、`contract`）。
值以 `SKIP:` 开头的表示对应接口未配置、已跳过并在日志提示，需补配置后重跑该合同。
台账里有 ID 的步骤会跳过，避免重复写入。

## 复交给人工的清单

- 新建的客户草稿 ID 与缺失的工商信息占位字段；
- 走项目补录的合同（跳过了投标授权）及其财务项目名称/编号；
- 命中已有客户、投标登记已选中该甲方的合同；
- 所有草稿 ID 总表。**不点最终提交**，由人逐条核对后手动提交。
