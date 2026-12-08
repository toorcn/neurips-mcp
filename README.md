# neurips-mcp

An **unofficial, read-only [MCP](https://modelcontextprotocol.io) server** for the
NeurIPS conference app. It lets an AI assistant (Claude, etc.) search the
programme and — when you sign in with your own attendee account — browse the
attendee directory and your notifications, through clean tools instead of the
app's UI.

> Not affiliated with or endorsed by the NeurIPS Foundation. Use it only with
> your own account, for your own access. See **[Ethics & terms](#ethics--terms)**.

## What it does

| Tool | Auth | Description |
|------|------|-------------|
| `search_papers` | — | Search papers/posters by title, author, abstract, topic |
| `get_paper` | — | One programme entry by id |
| `programme_stats` | — | How many entries are loaded |
| `search_attendees` | you | Search the directory by name/bio and/or affiliation |
| `get_attendee` | you | One attendee profile by id |
| `list_notifications` | you | Your conference announcements |
| `whoami` | you | Your identity + backend reachability |
| `directory_collection` | you | Which Firestore collection backs the directory |

The programme tools work for anyone. The rest act **as you** and return only what
your account is already allowed to see.

## How it works

The NeurIPS app is a React Native / Expo app backed by:

- **Firebase** (project `neurips-e8ba7`) — Firestore for the attendee directory
  and event data, Firebase Storage for photos, Firebase Auth for login.
- **Django REST** at `neurips.cc/api/mobile/...` — notifications, profile,
  bookmarks, scanned contacts (token auth).
- **Stream** — chat/DMs (not used by this server).

This server reproduces the **client** side: it authenticates to Firebase with
your account and reads Firestore + the REST API over HTTPS. All access is
enforced by the project's Firebase Security Rules exactly as for the app, so the
server can never see more than you can. The Firebase values baked in are the
app's *public client* identifiers (they ship in every copy of the app); your
personal tokens live only in your local `.env`.

The public programme comes from the open dataset at
`neurips.cc/static/virtual/data/neurips-<year>-orals-posters.json`.

## Quick start (local, stdio)

```bash
git clone https://github.com/toorcn/neurips-mcp
cd neurips-mcp
uv sync            # or: pip install .
cp .env.example .env   # fill in credentials for attendee tools (see docs/AUTH.md)

# programme-only, no credentials needed:
uv run neurips-mcp --transport stdio
```

Add to Claude Desktop (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "neurips": {
      "command": "uv",
      "args": ["--directory", "/path/to/neurips-mcp", "run", "neurips-mcp"],
      "env": { "NEURIPS_FIREBASE_REFRESH_TOKEN": "..." }
    }
  }
}
```

## Self-hosting (HTTP)

```bash
cp .env.example .env     # add your credentials
docker compose up -d     # serves MCP over streamable-HTTP on :8000
```

The endpoint is `http://<host>:8000/mcp`. Put it behind your own TLS/reverse
proxy and auth if you expose it beyond localhost — it carries your session.

Without Docker:

```bash
uv run neurips-mcp --transport http --host 0.0.0.0 --port 8000
```

## Authentication

See **[docs/AUTH.md](docs/AUTH.md)**. In short: provide a Firebase refresh token
(preferred), a custom token, or email+password, in `.env`. Then verify + discover
your directory collection:

```bash
uv run python scripts/discover.py
```

## Status / known unknowns

This is reverse-engineered from the official app's observed behaviour. Two things
are deployment-specific and auto-handled but may need a nudge:

- **Directory collection name** — auto-discovered from a candidate list; override
  with `NEURIPS_DIRECTORY_COLLECTION` if discovery misses.
- **`request-tokens` handshake** — the Firebase→Django token exchange shape can
  vary; set `NEURIPS_DRF_TOKEN` directly if the notification tools 401.

PRs welcome, especially confirming collection names/fields for a given year.

## Ethics & terms

- **Your access only.** Sign in as yourself; don't use someone else's account.
- **No bulk scraping.** Results are capped (`NEURIPS_MAX_RESULTS`) and requests
  are throttled by default. Don't remove these to harvest the directory.
- **Respect visibility.** The directory only shows attendees who opted to be
  visible; the server honours that because Firebase does.
- **Respect the conference's terms.** Programmatic access may be against the
  app's or conference's terms of use. You are responsible for your use. Consider
  asking the organisers (`mobile-support@eventhosts.cc`) about an official API.
- **Privacy.** Don't republish attendees' personal data. Delete cached data after
  the event.

MIT licensed. See [LICENSE](LICENSE).
