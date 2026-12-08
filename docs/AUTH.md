# Authentication

The public tools (`search_papers`, `get_paper`, `programme_stats`) need **no
credentials**.

The attendee/notification tools act **as you**, using the token bundle the app
receives when you sign in. When you open the app and log in with your email, the
app calls:

```
POST https://neurips.cc/api/mobile/request-tokens
```

and the JSON response contains everything the client needs:

```json
{
  "conference_id": "NeurIPS 2026",
  "user_id": 600448,
  "auth_token": "<40-char Django REST token>",
  "firebase_token": "<Firebase custom token>",
  "streamchat_token": "...",
  "streamchat_user": { "id": "...", "name": "...", "email": "..." },
  "algolia": {
    "app_id": "DF83EJF5BO",
    "attendees_search_key": "<restricted search key>",
    "attendees_index": "attendees-prod",
    "events_search_key": "...",
    "events_index": "events-prod"
  }
}
```

This server only needs `auth_token` (for notifications/profile) and the `algolia`
block (for attendee + event search). The Algolia **search** key is read-only and
scoped server-side to `visible:true` on the attendees index, so it can only ever
return attendees who chose to be visible — you cannot widen it.

## Getting your bundle

Capture that one response once with an HTTPS proxy you control (e.g. mitmproxy),
then save it to a file.

1. Run mitmproxy and trust its CA on the device running the app.
2. Point the device (or an iPad-app-on-Mac) at the proxy.
3. Sign out and back in to the NeurIPS app.
4. Find the `POST /api/mobile/request-tokens` response and save its JSON body as
   `bundle.json` in this repo (it's gitignored).

> Only the auth calls and this REST endpoint traverse the proxy; the directory's
> live updates use Firestore gRPC, which won't appear — that's fine, this server
> reads the directory from Algolia, not Firestore.

Point the server at it:

```
# .env
NEURIPS_BUNDLE_FILE=./bundle.json
```

Or set the individual values (`NEURIPS_DRF_TOKEN`, `NEURIPS_ALGOLIA_APP_ID`,
`NEURIPS_ALGOLIA_ATTENDEES_KEY`, ...) — see `.env.example`.

## Verify

```bash
uv run python scripts/discover.py
```

It prints how many visible attendees are in the index, a couple of samples, and
your notification counts. Values are not written anywhere.

## Lifetime

The Algolia search key observed in the wild carries no `validUntil`, and the
Django token is static, so one capture typically lasts the whole conference. If
`search_attendees` starts returning a 403 (`key expired or scoped out`),
re-capture the bundle.
