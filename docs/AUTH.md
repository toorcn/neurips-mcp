# Authentication

The public tools (`search_papers`, `get_paper`, `programme_stats`) need **no
credentials** — they read the schedule JSON that NeurIPS publishes openly.

The attendee/notification tools act **as you**. They sign in to the conference's
Firebase project with *your* account and can only ever see what you can already
see in the app (your visibility settings and the project's Security Rules apply
unchanged). You therefore need to give the server your own Firebase session.

There are three ways, in order of preference.

## 1. Firebase refresh token (recommended)

A refresh token is long-lived; the server exchanges it for short-lived ID tokens
automatically.

How to obtain yours depends on how you use the app. The cleanest, developer-
friendly route is to capture it once from your own device/app session with an
HTTPS proxy you control (e.g. mitmproxy):

1. Point your device or an iPad-app-on-Mac at your proxy and trust its cert.
2. Sign out and back in to the NeurIPS app.
3. Look for a request to `https://securetoken.googleapis.com/v1/token` or
   `identitytoolkit.googleapis.com/v1/accounts:sign*`. The JSON response contains
   `refresh_token` (and `id_token`).

Put it in `.env`:

```
NEURIPS_FIREBASE_REFRESH_TOKEN=AMf-...
```

> Note: Firestore directory traffic in the app uses native gRPC and will **not**
> appear in an HTTP proxy. Only the auth calls (and this server's REST reads) do.
> That is expected — this server reads Firestore over REST, not gRPC.

## 2. Custom token

If you have obtained a Firebase **custom token** from the app's backend
(`/api/mobile/request-tokens`), set:

```
NEURIPS_FIREBASE_CUSTOM_TOKEN=eyJ...
```

The server calls `accounts:signInWithCustomToken` with it.

## 3. Email + password

If your attendee account has a password set (email/password sign-in is enabled
on the project), set:

```
NEURIPS_EMAIL=you@example.com
NEURIPS_PASSWORD=...
```

## Verifying

After setting any of the above:

```bash
uv run python scripts/discover.py
```

This signs in, finds the attendee Firestore collection, and prints its field
names (values redacted). If it reports a collection, set it explicitly for speed:

```
NEURIPS_DIRECTORY_COLLECTION=users
```

## The neurips.cc REST token

Notifications and profile come from `neurips.cc/api/mobile`, which uses a Django
token (`Authorization: Token ...`). If you have it, set `NEURIPS_DRF_TOKEN`.
Otherwise the server attempts to obtain one from your Firebase session via the
`request-tokens` endpoint; the exact handshake can vary between app versions.
