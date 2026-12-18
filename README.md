# spa-bulk-prefill

一个面向 Agent 的技能：**通过已登录 SPA / 老式 Web 平台自己的 REST 接口，把源文档批量预填成可复核的表单草稿**，不需要平台提供公开 API。

## 能做什么

- 扫描 Vue / React 等前端 JS 分块，还原系统的 REST 接口、鉴权方式和请求约定。
- 复用用户浏览器里的实时登录态（SSO 票据 / Cookie）换取 API 令牌。
- 读取每个表单的服务端配置，自动梳理必填字段、字典、级联、子表与附件要求。
- 通过平台自己的保存接口批量写入**草稿**记录，回读校验后输出台账，交由人工逐份复核并最终提交。

源于一次真实实践：9 份合同 × 4 类表单 = 36 条草稿，含附件上传、按文件名批量改名与逐条回读验证。

## 安装

把 `spa-bulk-prefill/` 复制到你的 Agent 技能目录：

```bash
cp -r spa-bulk-prefill ~/.workbuddy/skills/
```

之后直接让 Agent「把某系统里的数据批量预填成草稿」，技能会按描述自动触发。

## 目录

| 文件 | 作用 |
|---|---|
| `spa-bulk-prefill/SKILL.md` | 主流程、硬性边界、踩坑清单 |
| `references/recon-and-auth.md` | JS 包扫描、会话票据提取、SSO 换令牌 |
| `references/form-config-and-save.md` | 表单配置结构、保存请求体、子表与附件规则 |
| `references/case-study.md` | 脱敏案例与具体报错对照 |
| `scripts/scan_spa_endpoints.py` | 下载前端分块并列出 API 路径 |

## 安全边界

这个技能刻意坚持「只写草稿 + 人工复核」：不启动审批流程、不点最终提交、不打印任何凭据，并要求把每条新建记录的 ID 和占位值如实交给人工核对。

## 许可证

MIT
