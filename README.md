# spa-bulk-prefill

**用于中国煤炭地质总局（中煤总局）项目管理一体化平台**的 Agent 技能：**通过已登录 SPA / 老式 Web 平台自己的 REST 接口，把源文档批量预填成可复核的表单草稿**，不需要平台提供公开 API。

## 能做什么

- 扫描 Vue / React 等前端 JS 分块，还原系统的 REST 接口、鉴权方式和请求约定。
- 复用用户浏览器里的实时登录态（SSO 票据 / Cookie）换取 API 令牌。
- 读取每个表单的服务端配置，自动梳理必填字段、字典、级联、子表与附件要求。
- 通过平台自己的保存接口批量写入**草稿**记录，回读校验后输出台账，交由人工逐份复核并最终提交。

本次已在中煤总局项目管理一体化平台实测跑通：9 份合同 × 4 类表单 = 36 条草稿，含附件上传、按文件名批量改名与逐条回读验证。固定流程见 `references/fixed-flow.md`，通用方法也可迁移到其他同构 SPA 平台。

## 同事实际只需要做三件事

**在 Chrome 登录平台 → 把合同 PDF 放到一个文件夹 → 告诉 Agent 要预填。**

剩下的配置（用户信息、单位/部门、令牌）和脚本执行都由 Agent 自动完成，同事只需在 Agent 问到时确认一下「分管领导」是谁。

## 给同事：使用步骤

1. **安装技能**：把 `spa-bulk-prefill/` 复制到 `~/.workbuddy/skills/`。
2. **拿到自己的令牌**：在 Chrome 登录平台后，让 Agent 按 `references/recon-and-auth.md` 从浏览器会话取 `access_token`；或先调用一次平台登录接口。
3. **生成配置（不用手工填）**：`uid / name / login_id / depart_uid / sub_company_name` 由 Agent 从登录返回自动取出；申请单位、申请部门取自表单默认值；只有「分管领导」需要人确认一下。Agent 会自动生成 `config.json`，无需同事逐项手填。
4. **准备合同清单**：复制 `scripts/contracts.example.json`，每条合同填 `code / name / owner / amount / start / end / sector / region / fight / ftype / funding / industry / file`。`name` 直接用文件名主干（含编码）。
5. **先试点一份**：
   ```bash
   python3 scripts/platform_prefill.py --config config.json --contracts contracts.json --ledger ledger.json --pilot
   ```
6. **批量跑**：去掉 `--pilot`；中断后重跑会按台账跳过已完成步骤。
7. **人工复核**：打开平台草稿逐份检查后点提交。

## 使用前提（务必先确认）

- **账号权限**：同事账号本身要有「投标授权、项目创建、收入合同评审、收入合同录入」的菜单权限；直签模式不需要审批流程。
- **令牌按人不同**：`access_token`、`uid`、`depart_uid`、`login_id` 必须填同事自己的，不能直接用别人的。
- **单位信息按人不同**：`apply_unit`、`sub_company_name`、`depart_uid` 要换成同事所在单位的；`supervisor_uid / supervisor_name` 换成分管领导。
- **分类字段**：`sector`（产业板块）、`fight / ftype`（战新分类）、`funding`（资金来源）、`industry`（所属行业）需按项目实际填写，战新口径参考本单位《战新计算表》，不确定的标注待办公室确认。
- **占位值**：甲方联系人/电话/邮箱、乙方联系人/电话/邮箱在合同里缺失时脚本会用占位值（测试联系人 / 13800000000 / test@example.com），复核时必须替换为真实信息。
- **日期**：`start` 为合同签订日期，`end` 为合同截止日期；工期天数由脚本按日期差计算。
- **平台字段变更**：若平台调整了表单字段或选项，先对照 `references/fixed-flow.md` 和 `/api_v1/form/{formKey}/config` 核对，再改脚本里的字段映射。
- **只写草稿**：脚本固定 `ifSaveWorkflow:false`，不会提交审批；草稿需人工在页面复核后点提交。

## 安装（Agent 使用）

```bash
cp -r spa-bulk-prefill ~/.workbuddy/skills/
```

之后直接让 Agent「把某系统里的数据批量预填成草稿」，技能会按描述自动触发。

## 目录

| 文件 | 作用 |
|---|---|
| `spa-bulk-prefill/SKILL.md` | 主流程、硬性边界、踩坑清单 |
| `references/fixed-flow.md` | 已跑通的固定流程：4 张表单字段映射、收款计划、附件、批量顺序 |
| `references/recon-and-auth.md` | JS 包扫描、会话票据提取、SSO 换令牌 |
| `references/form-config-and-save.md` | 表单配置结构、保存请求体、子表与附件规则 |
| `references/case-study.md` | 脱敏案例与具体报错对照 |
| `scripts/platform_prefill.py` | 可直接运行的四表单批量预填脚本（带台账/重试） |
| `scripts/config.example.json` | 配置模板 |
| `scripts/contracts.example.json` | 合同清单模板 |
| `scripts/scan_spa_endpoints.py` | 下载前端分块并列出 API 路径 |

## 安全边界

这个技能刻意坚持「只写草稿 + 人工复核」：不启动审批流程、不点最终提交、不打印任何凭据，并要求把每条新建记录的 ID 和占位值如实交给人工核对。

## 许可证

MIT
