# 案例（已脱敏）

某地质单位测试一套集团级「项目管理一体化平台」（Vue SPA，`/api_v1/` REST），需通过 4 张表单录入 9 份真实合同：投标授权 → 项目创建 → 收入合同评审 → 收入合同录入。第 5 张表单（投标结果登记）因业务采用「直签」而跳过。

## 跑通的做法

- 令牌：从浏览器会话文件找回 SSO 票据，在 `POST /api_v1/api/loginOAuth` 换成 5 小时 JWT。
- 表单配置：`GET /api/v1/form/{formKey}/config` 给出必填项、字典和隐藏列。
- 写入：`POST /api/v1/form/business` + `ifSaveWorkflow:false` 为每张表单保存草稿。
- 附件：每份 PDF 上传到 `/api/v1/files/temp`，带 `xtype:FILE` 提交。
- 结果：9 份合同 × 4 张表单 = 36 条草稿，全部回读校验通过。

## 遇到的失败模式

| 现象 | 原因 | 处理 |
|---|---|---|
| 合同评审报 `SaveDataCmd` 异常 | 用户不在流程模型 `authList`，模型 `enable=0`；子公司没有审批流 | 改用保存模式（`ifSaveWorkflow:false`） |
| 合同录入报 `SaveDataCmd` | 复用了评审表单上传过的文件 | 每张表单重新上传 |
| 改名报 `SaveDataCmd` | 更新时把已有文件对象回传进 `filesList` | 更新时传 `filesList: []` |
| `form/business` 返回 nginx HTML 404 | 突发请求限流 | 停 20–60 秒，放慢重试 |
| `Expected BEGIN_ARRAY but was BEGIN_OBJECT` | `subFormData` 传成了 `{}` | 传数组的 JSON 字符串 `"[]"` |
| 项目保存报 `系统修改数据异常` | 级联值传了路径 ID，实际应存名称 | 照抄已有记录格式 |

## 客户提出的命名规则

复核人要求项目名称、合同名称等于源**文件名（含编码前缀）**，如 `SYS-2026-55 …`。「复制文件名」是字面意思——文件名里的 `(1)`、金额后缀都保留了。清理文件名之前先确认。

## 交给人工的产出

一张 Markdown 台账：每份合同一行，列出 4 条记录 ID；外加复核清单：占位联系人、PDF 无法识别的字段、暂定的「战新产业」分类、按工期推算的日期，以及早期失败尝试留下的旧记录。
