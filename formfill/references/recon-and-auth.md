# 接口侦察与鉴权

## 0. 最快路径：让用户手动复制登录 Cookie（跨平台通用）

当 Agent 的浏览器工具不能执行 JS、读不到浏览器会话文件，或用户在 Windows/Edge 上时，**直接让用户手动复制，不要尝试地址栏 javascript、DevTools 注入或解密 Cookie 数据库**。

请用户按下面做（Edge / Chrome 相同）：

1. 浏览器登录平台，能看到首页。
2. 按 `F12` 打开开发者工具 → 「应用程序 / Application」→ 左侧「存储 / Storage」→「Cookie」→ 点平台地址。
3. 找到 `access_session@01`（或 `access_securt@01`），双击「值 / Value」全选复制（是一段 JSON）。
4. 把复制内容发给 Agent。

Agent 从 JSON 里取 `access_token` 字段即可；不需要浏览器会话文件，也不需要解密。这一步失败就停下来等用户给值，不要自创方案。

## 1. 扫描前端包

```bash
curl -s http://HOST/ -o index.html
grep -oE 'src=[^ >]+\.js' index.html
```

下载 `app.*.js`、`vendor.*.js`、`manifest.*.js` 以及 manifest 里的所有分块（`static/js/<id>.<hash>.js`），然后提取接口：

```bash
grep -ohE '"/api_v[0-9]+/[a-zA-Z0-9_/{}-]+"' app.js chunks/*.js | sort -u
```

`scripts/scan_spa_endpoints.py` 可自动完成 首页 → 分块 → 接口列表。

搜索 `baseURL`、`restPost`、`Authorization`、`withCredentials` 定位请求封装，记录：

- base URL 和前缀（`/api_v1/`）
- 鉴权头名称（常见 `Authorization: <token>`）
- 额外请求头（有的系统加 `access_secure: 公司UID,0,用户UID`）
- 每次请求追加的查询参数（`app_id=01`、`_n=<时间戳>`、`corp_id`）

## 2. 获取实时令牌

优先复用用户已有的浏览器登录态，而不是索要密码。

**会话/Cookie 存储（仅当能直接读浏览器数据时用）**：macOS Chrome 的会话标签在 `~/Library/Application Support/Google/Chrome/Default/Sessions/`；Windows Chrome 在 `%LOCALAPPDATA%\Google\Chrome\User Data\Default\Sessions\`，Edge 在 `%LOCALAPPDATA%\Microsoft\Edge\User Data\Default\Sessions\`；`strings -a Sessions/* | grep -oE 'http://HOST[^ "]{0,160}'` 常能发现类似 `/#/login?token=AT-…` 的 OAuth 回调地址。站点 Cookie 可能在 `Default/Cookies`（SQLite，值加密）或只存在内存里；用会话文件可绕开解密。

**换取令牌**：SPA 登录页通常把票据 POST 到交换接口：

```
POST /api_v1/api/loginOAuth  {"token": "<AT-票据>", "app_id": "01"}
→ {"status":200, "access_token":"<JWT>", "expire":18000, ...}
```

**密码登录**（仅在用户同意时）：登录页会对凭据加密后再 POST `/api_v1/token`。在包里找加密模块（搜 `enc.Utf8.parse`、`AES`、硬编码的 key/IV），常见形态是 AES-CBC + ZeroPadding + Base64。字段名要完全一致（`ifContainAuth`、`userId`、`password`、`signType`、`loginType`）。

**续期**：`POST /api_v1/refresh_token?access_token=…` 可能延长已过期令牌。

## 3. 验证

调用一个无害的 GET（`/api_v1/home/listCount`、`/api_v1/dic/.../items`），确认返回 `status:200` 的 JSON。不要打印令牌。

## 4. 请求卫生

- 令牌放临时文件，绝不回显到对话或日志。
- 用完删除临时登录响应：里面常有密码哈希、身份证号、手机号。
- 网关对 POST 突发返回 HTML 404 时，等 20–60 秒重试，同一请求之后通常能成功。
