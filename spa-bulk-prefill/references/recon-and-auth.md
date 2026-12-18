# Recon and auth

## 1. Scan the front-end bundle

```bash
curl -s http://HOST/ -o index.html
grep -oE 'src=[^ >]+\.js' index.html
```

Download `app.*.js`, `vendor.*.js`, `manifest.*.js` and every chunk listed in the manifest (`static/js/<id>.<hash>.js`). Then extract endpoints:

```bash
grep -ohE '"/api_v[0-9]+/[a-zA-Z0-9_/{}-]+"' app.js chunks/*.js | sort -u
```

`scripts/scan_spa_endpoints.py` automates index → bundles → endpoint list.

Find the request helper by searching for `baseURL`, `restPost`, `Authorization`, or `withCredentials`. Record:

- base URL and prefix (`/api_v1/`)
- auth header name (often `Authorization: <token>`)
- extra headers (some systems add `access_secure: companyUid,0,userUid`)
- query params appended to every call (`app_id=01`, `_n=<timestamp>`, `corp_id`)

## 2. Get a live token

Prefer the user's existing browser session over asking for a password.

**Session/cookie store.** Chrome keeps session tabs under `~/Library/Application Support/Google/Chrome/Default/Sessions/`; `strings -a Sessions/* | grep -oE 'http://HOST[^ "]{0,160}'` often reveals an OAuth callback URL like `/#/login?token=AT-…`. Cookies for the site may live in `Default/Cookies` (SQLite, encrypted values) or only in memory; the session file trick avoids decryption.

**Exchange the ticket.** SPA login pages usually POST that ticket to an exchange endpoint:

```
POST /api_v1/api/loginOAuth  {"token": "<AT-ticket>", "app_id": "01"}
→ {"status":200, "access_token":"<JWT>", "expire":18000, ...}
```

**Password login** (only with the user's consent): the login page encrypts credentials before POST `/api_v1/token`. Find the crypto module in the bundle (look for `enc.Utf8.parse`, `AES`, hard-coded key/IV). A common shape is AES-CBC + ZeroPadding + Base64. Replicate the exact field names (`ifContainAuth`, `userId`, `password`, `signType`, `loginType`).

**Refresh.** `POST /api_v1/refresh_token?access_token=…` may extend an expired token.

## 3. Verify

Call a harmless GET (`/api_v1/home/listCount`, `/api_v1/dic/.../items`) and confirm JSON `status:200`. Do not print the token.

## 4. Request hygiene

- Put the token in a temp file; never echo it in chat or logs.
- Clean up temp login responses: they often contain password hashes, ID numbers, phone numbers.
- If the gateway returns HTML 404 on a POST burst, sleep 20–60 s and retry; the same request usually succeeds later.
