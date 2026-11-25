# Jarvis app ↔ jarvis-assist.pro: login and activation API contract

Version 1 · 2026-11-24 · for the website / personal-cabinet developer.

This is what the Jarvis desktop app (Lite and PRO, one installer) expects
from the site. The app side is implemented in
`backend/services/cabinet_client.py` and `backend/services/edition_service.py`.

## 1. Flow

1. The customer pays on the site. The site creates an **order**, a **license
   key** bound to that order (edition `lite` or `pro`) and a **one-time
   download link** valid for 10 minutes. Key and link go out by email
   (and are visible in the cabinet).
2. On the first start Jarvis blocks the main window with an activation
   screen. The customer must **sign in with Google or Telegram**. Sign-in
   happens on the site in the default browser (the Telegram Login Widget
   only works on a web domain, so the app never talks to Google/Telegram
   directly).
3. The site redirects the browser back to the app's loopback address with a
   one-time `code`. The app exchanges it for tokens.
4. The customer enters the key. The app sends key + machine id. The site
   binds the key to this account and this PC. **A key that is already bound
   to another account or more PCs than its seats is refused.**
5. The site returns an **activation certificate** signed with the publisher
   Ed25519 private key. The app checks it with the public key built into the
   app and stores it. From then on Jarvis works offline; it re-checks the
   status online when the internet is available (at most once a day).
6. After activation the app shows a short step-by-step tour.

## 2. Base URL and conventions

* Base URL: `https://jarvis-assist.pro` (the app reads `JARVIS_CABINET_URL`
  to point at a staging site).
* JSON over HTTPS, UTF-8. Times are ISO 8601 UTC.
* Errors: HTTP 4xx/5xx with
  `{"error": {"code": "<machine_code>", "message": "<Russian text shown to the user>"}}`.
  The app shows `message` as is.
* Authenticated calls send `Authorization: Bearer <access_token>`.

## 3. Sign-in (browser + loopback, OAuth 2.0 authorization code with PKCE)

### 3.1 `GET /app/login` (web page, not JSON)

The app opens this URL in the default browser:

| Query param | Meaning |
|---|---|
| `provider` | `google` or `telegram` (preselects the button; the page may offer both) |
| `redirect_uri` | `http://127.0.0.1:<port>/oauth/callback` (port chosen by the app; any free port) |
| `state` | random string; must be returned unchanged |
| `code_challenge` | base64url(SHA-256(code_verifier)) |
| `code_challenge_method` | `S256` |
| `app_version` | e.g. `0.3.0` |

After a successful Google/Telegram sign-in the site redirects to
`<redirect_uri>?code=<one-time code>&state=<state>`.
On cancel/failure: `<redirect_uri>?error=<code>&error_description=<text>&state=<state>`.

Rules: accept only `redirect_uri` on `127.0.0.1` or `localhost`; the code is
single-use and expires in 5 minutes; if the person has no account yet, the
site creates one on first sign-in.

#### 3.1a "Signed in" page on the site's domain (2026-11-24)

The customer must not be left on a `127.0.0.1` page. The app's loopback
listener takes `code`/`state` from the query (checks `state`, exchanges the
code with its PKCE verifier exactly as before) and answers the browser with
`303 See Other` to `<base URL>/app/login/done` (on failure
`/app/login/done?error=<code>`). The code is never passed to that page.

* `GET /app/login/done` — site page "Вход выполнен" with a "В кабинет"
  button (`/cabinet`); with `?error=access_denied` it says "Вход отменён",
  with any other `error` "Вход не выполнен".
* `GET /app/login/done/status` — used by that page only. The site sets an
  HttpOnly cookie `jv_app_done` when it issues the code and reports
  `{"status": "waiting" | "ok" | "failed" | "unknown", "name": "..."}`;
  `ok` appears once the app has exchanged the code at `/api/v1/app/token`.

App side: `_CallbackServer.done_url` in
`backend/account/application/google_oauth.py`, set by
`CabinetClient._login_flow`. An app build without it still works: it shows
its own local page.

### 3.2 `POST /api/v1/app/token`

Request:
```json
{"grant_type": "authorization_code", "code": "...", "code_verifier": "...", "redirect_uri": "http://127.0.0.1:8766/oauth/callback"}
```
or
```json
{"grant_type": "refresh_token", "refresh_token": "..."}
```
Response 200:
```json
{
  "access_token": "...", "refresh_token": "...", "expires_in": 3600,
  "account": {"id": "acc_123", "name": "Иван", "email": "i***@gmail.com", "provider": "google"}
}
```
Errors: `invalid_grant` (bad/expired code or refresh token).

**E-mail in `account` (requested 2026-11-24):** return the account's real
e-mail to the app (it is the signed-in user's own address, sent over HTTPS
with a Bearer token), not the masked `d***@gmail.com` used on public pages.
The app fills the local profile («Электронная почта») from it and shows it in
the account window; a masked value is ignored. Optional `picture` (URL of the
Google/Telegram avatar) may be added for a future avatar sync.

#### 3.2a E-mail and password (2026-11-24, implemented in `lib/applink.js`)

For customers who registered on the site with an e-mail that is not Gmail
(no Google/Telegram), the app's first-start screen has e-mail and password
fields and calls the same endpoint:

```json
{"grant_type": "password", "email": "ivan@mail.ru", "password": "...",
 "device_name": "DESKTOP-1A2B", "app_version": "0.3.0"}
```
Response 200: the same token response as above (with `account`;
`account.provider` is `"password"`). The account is the same cabinet account
(`db.users`), so licenses, orders and devices are shared with the site.
`device_name` is shown in the cabinet under "Вход в приложении".

Server rules — reuse the logic of `POST /api/cabinet/login` in
`lib/cabinet.js` (same `checkPass`, same rate limits per IP and per e-mail,
same Russian messages), but issue app tokens (`issueTokens`) instead of the
`jv_user` cookie:

| Case | HTTP | `error.code` | `error.message` (shown as is) |
|---|---|---|---|
| wrong e-mail or password | 401 | `invalid_credentials` | Неверная почта или пароль |
| account has no password (Google/Telegram sign-up) | 400 | `password_not_set` | Для этой почты пароль не задан: войдите через Google или Telegram, или задайте пароль на сайте («Забыли пароль?»). |
| blocked | 403 | `account_blocked` | Доступ для этого аккаунта ограничен. Напишите в поддержку. |
| too many attempts | 429 | `too_many_attempts` | Слишком много попыток. Подождите 15 минут или восстановите пароль. |

Never log the password; the app sends it only over HTTPS and does not store
it (it keeps only the returned tokens, DPAPI-encrypted). "Forgot password"
and registration stay on the site: the app opens `/cabinet` in the browser.

### 3.3 `GET /api/v1/app/me` (Bearer)

Response 200: `{"account": {...as above...}, "licenses": [{"id": "lic_1", "edition": "lite", "status": "active", "seats": 1, "devices": 1}]}`

### 3.4 `POST /api/v1/app/logout` (Bearer)

Revokes the refresh token. Response 204.

## 4. Activation

### 4.1 `POST /api/v1/licenses/activate` (Bearer)

Request:
```json
{
  "key": "JRV-XXXX-XXXX-XXXX-XXXX",
  "machine_id": "32 hex chars, SHA-256 of the PC's MachineGuid + MAC, no personal data",
  "machine_name": "DESKTOP-1A2B",
  "app_version": "0.3.0"
}
```
Server rules:
* the key exists and is not revoked/refunded;
* first activation binds the key to the signed-in account (`owner`);
* a key owned by another account → `403 key_owned_by_other_account`;
* the same `machine_id` activating again → success (reinstall), no new seat;
* a new `machine_id` when all seats are used → `409 seats_exhausted`
  (Lite 1 PC, PRO 2 PCs, per the site);
* rate-limit wrong keys (e.g. 10 per hour per account) → `429 too_many_attempts`.

Response 200:
```json
{"certificate": "JARVIS-<base64url(payload)>.<base64url(signature)>"}
```
`payload` is compact JSON (sorted keys, no spaces) signed with Ed25519 by the
publisher private key:
```json
{
  "p": "jarvis",
  "ed": "lite",
  "id": "lic_1",
  "acc": "acc_123",
  "to": "Иван",
  "machine": "<machine_id from the request>",
  "seats": 1,
  "iat": "2026-11-24T16:00:00Z",
  "iss": "Tandem Marketing"
}
```
The app refuses a certificate whose signature does not verify, whose `p` is
not `jarvis`, or whose `machine` differs from this PC.

Reference signer (Python, `cryptography`): `sign_payload()` in
`backend/services/edition_service.py`; key pair tool:
`packaging/license/jarvis_license.py init` — the **private** key goes to the
site's server secret storage only; the **public** key ships in the app
(`backend/services/license_public_key.txt`).

Other errors: `404 key_not_found`, `410 key_revoked`.

### 4.2 `POST /api/v1/licenses/status` (Bearer)

Request: `{"license_id": "lic_1", "machine_id": "..."}`
Response 200: `{"status": "active" | "revoked" | "moved", "edition": "lite" | "pro", "certificate": "<fresh certificate, optional>"}`

The app calls it at most once a day when online. `revoked` (refund) or
`moved` (seat released in the cabinet) returns the app to the activation
screen. Offline the stored certificate keeps working.

### 4.3 `POST /api/v1/licenses/deactivate` (Bearer)

Request: `{"license_id": "lic_1", "machine_id": "..."}` → 204. Frees the seat
(used by "Deactivate this PC" in the app; the cabinet should offer the same
per device).

### 4.4 Upgrade Lite → PRO

Handled on the site (the Lite price is credited). After payment the same
`license_id` becomes `edition: "pro"`; the next `status` call returns a
fresh PRO certificate, no new key needed.

## 5. Download link (site only, the app does not call it)

One-time link, valid 10 minutes after it is issued, re-issuable from the
cabinet. The app does not depend on it.

## 6a. Status 2026-11-24

Implemented on the site in `jarvis-site/lib/applink.js` (sections 3–5), verified
end to end locally with the real `CabinetClient` and `EditionService`
(sign-in, activation, reinstall on the same PC, refusal for another account,
`seats_exhausted`, release in the cabinet → `moved`, refresh, logout,
one-time link). The signing key goes to the server `.env` as
`LICENSE_SIGNING_KEY`; `deploy/enable-activation.ps1` uploads it and deploys.
Added later the same day: e-mail + password grant (3.2a), the "signed in"
page on the domain (3.1a), per-PC "Освободить" in the admin
(`POST /api/admin/licenses/:id/release`, body `{"machine": "..."}`).
Not yet done: Lite → PRO upgrade (4.4).

## 6. How this fits the current site (C:\projects\Jarvis Landing\jarvis-site)

Read-only review, 2026-11-24. The site is Node/Express with a JSON store
(`lib/db.js`), cabinet accounts in `lib/cabinet.js` (cookie session
`jv_user`), Google OAuth (`/auth/google` → `/auth/google/callback` →
redirect to `/cabinet`), Telegram Login Widget (`POST /auth/telegram`),
orders with `plan` = `lite` | `pro` and `status` = `paid` (`markPaid()` in
`server.js` calls `cab.orderPaid()`, which e-mails the customer). There are
**no license keys and no app API yet**. What to add:

1. **License keys at payment.** In `markPaid()` (or `cab.orderPaid()`)
   create `db.licenses[]`: `{id, orderId, plan, keyHash, keyTail, seats:
   plan==='pro'?2:1, ownerUid:null, devices:[], status:'active'}`; put the
   plain key into the `orderPaid` e-mail and the cabinet order card.
2. **`/app/login`.** Reuse the existing sign-in: if `userOf(req)` already
   has a session, immediately redirect to the loopback `redirect_uri` with
   a one-time code; otherwise show the existing Google and Telegram buttons.
   Store `{redirect_uri, state, code_challenge}` in a short-lived cookie (as
   `jv_oauth` does) so that `/auth/google/callback` and the Telegram handler
   return to `/app/login` instead of `/cabinet` and finish the redirect.
3. **App tokens.** The app cannot use the `jv_user` cookie. Issue separate
   app tokens (`db.appTokens`, stored hashed like `db.userSessions`) from
   `/api/v1/app/token`; refresh tokens live 90 days.
4. **Ownership.** A paid order belongs to the account whose verified e-mail
   matches the order (`ordersOf()`), but a Telegram-only account has no
   e-mail. So the key itself is the proof: the first account that activates
   a key becomes its owner (`ownerUid`); any other account gets
   `key_owned_by_other_account`.
5. **Cabinet UI.** Show licenses with their devices and a "release this PC"
   button (calls the same logic as `/api/v1/licenses/deactivate`). Show the
   Lite → PRO upgrade.
6. **Signing key.** Run `packaging/license/jarvis_license.py init --home
   <folder outside both projects>`, put the private key into the server's
   secret settings (like `yookassa.env`), never into `db.json` or Git.

## 7. Security notes for the site

* Never put the private signing key in the app, the installer or the
  frontend; sign certificates only on the server.
* Store keys hashed (e.g. SHA-256) plus a short visible suffix for support.
* Log activations (account, license, machine_id, time, IP) for support.
* CORS is not needed: the app calls the API directly, not from a browser page.
