# Optional Authentication Design

**Status: proposal only. No authentication code exists and no provider account was
created.** Approval is required before implementation.

## 1. Guest experience first

Guests can open the site, choose a committed scenario, build, run and reset without
registering. Guest sessions are temporary: they live in the API process and disappear on
restart, redeploy or free-tier sleep. A guest may optionally save an airport and receives a
restore token (see [`PERSISTENCE.md`](PERSISTENCE.md)).

Accounts are only for people who want their saved airports and, later, experiment
histories to survive and be listed across devices. Nothing in the game loop requires an
account.

## 2. Provider evaluation

A provider search returned no dedicated auth vendor in the catalog beyond Firebase
Authentication (the other result was a notification service that explicitly cannot replace
Google OAuth). Two viable designs:

### Option A — Google Identity Services directly (recommended)

- Frontend loads Google Identity Services, the user clicks the standard Google button, and
  Google returns an ID token (a signed JWT) to the page.
- The frontend sends the ID token to the backend as `Authorization: Bearer <id_token>`.
- The backend verifies signature, issuer, audience (`GOOGLE_CLIENT_ID`) and expiry with the
  official `google-auth` library on each request, then uses the token's stable `sub` claim
  as `owner_id`.
- No password system, no client secret for the ID-token flow, no session table, no extra
  vendor beyond a Google Cloud OAuth client.
- Free. Maintenance is limited to the OAuth consent screen and keeping the client ID
  configured.

This is the smallest design that satisfies "optional Google sign-in" without building
identity infrastructure.

### Option B — Firebase Authentication

Firebase Auth adds a managed SDK, multiple providers, session helpers and anonymous auth.
It still uses Google underneath for Google sign-in. The backend would verify Firebase ID
tokens with the Firebase Admin SDK, which requires a service-account credential stored as a
Render secret. It is reasonable if the product later wants several providers or Firebase's
client session handling. For this single-provider, single-app case it adds configuration
and a long-lived secret without changing the user experience.

**Recommendation: Option A.** Revisit Option B only if more providers or managed user
records become a requirement.

## 3. Backend identity validation

1. Read `Authorization: Bearer <token>`; reject missing or malformed headers with 401.
2. Verify the JWT against Google's published keys:
   - signature and `alg`,
   - `iss` is `https://accounts.google.com` or `accounts.google.com`,
   - `aud` equals the configured client ID,
   - `exp` is in the future.
3. Reject on any failure; never trust a client-supplied user id or email.
4. Use `sub` (stable, opaque) as `owner_id`. Do not key records on email, which can change.
5. Optionally require `email_verified` only if email is displayed or used.

Verification is stateless. No token is stored, and no database lookup is needed on each
request unless the user record must be refreshed. Google's keys rotate automatically
through the library.

## 4. Associating saved records

- `sim_saved_airports.owner_id` stores the Google `sub` for saves created while signed in.
- Guests keep token-only saves. After sign-in, a guest can claim a save by presenting its
  token; the backend verifies the token hash and sets `owner_id`.
- `GET /api/saved` returns only rows whose `owner_id` matches the verified subject.
- A save with `owner_id = NULL` is reachable only with its restore token.
- Deleting an account would mean deleting or anonymising its saved rows; define this policy
  before launch.

## 5. Token handling and transport

- The ID token is held in memory in the React app, not in `localStorage`, to reduce
  exposure to XSS. A page reload requires a new sign-in click.
- The API is on a different origin from the static site, so a bearer header is simpler than
  cross-site cookies. `Authorization` is already an allowed CORS header; credentials stay
  disabled.
- The frontend never receives a client secret, database URL or refresh token.
- HTTPS is mandatory on Render; tokens must never be sent over plain HTTP.

## 6. Configuration and maintenance

| Variable | Where | Secret | Purpose |
|---|---|---|---|
| `GOOGLE_CLIENT_ID` | API | No | Audience check for ID tokens |
| `VITE_GOOGLE_CLIENT_ID` | Static site (build) | No | Google button initialization |
| `FIREBASE_*` | API/static | Some, if Option B | Only if Firebase is chosen |

Additional setup: a Google Cloud project, an OAuth consent screen, an authorised JavaScript
origin for the Render static site, and the client ID. No database migration is needed for
authentication itself; only `owner_id` on saved airports (see persistence proposal).

## 7. What is not being built

- No custom password storage, password reset, email verification or MFA.
- No auth requirement for playing.
- No social providers other than Google initially.
- No admin roles or sharing between accounts.

## 8. Approval gates

- **Not implemented:** sign-in button, token verification, `/api/saved` authorization and
  guest-save claiming.
- **Not created:** Google Cloud OAuth client or Firebase project.
- Next action: approve Option A (or choose Option B), confirm the account/owner semantics,
  then implement behind tests with a mocked verifier and one manual Google sign-in check.
