# neurips-mcp

<p align="center">
  <img src="docs/hero.png" alt="Ask the NeurIPS conference instead of fighting the app: one question fans out to search_papers, search_attendees, and search_events." width="820">
</p>

An **unofficial [MCP](https://modelcontextprotocol.io) server** for the NeurIPS
conference app. It lets an AI assistant (Claude, etc.) search the programme and —
when you supply your own sign-in bundle — the attendee directory, events, your
notifications, and your chat conversations, through clean tools instead of the
app's UI.

Everything is **read-only except one tool**: `send_direct_message`, which is
gated behind an explicit `confirm=true` and acts only as you. If you never pass
`confirm`, the server never sends anything.

> Not affiliated with or endorsed by the NeurIPS Foundation. Use it only with
> your own account, for your own access. See **[Ethics & terms](#ethics--terms)**.

## Tools

| Tool | Auth | Description |
|------|------|-------------|
| `search_papers` | — | Search papers/posters by title, author, abstract, topic |
| `get_paper` | — | One programme entry by id |
| `programme_stats` | — | How many entries are loaded |
| `search_attendees` | you | Search the directory by name and/or affiliation |
| `get_attendee` | you | One attendee by objectID / user_id |
| `directory_stats` | you | Count of visible attendees |
| `search_events` | you | Search the events index (talks, posters, socials) |
| `list_notifications` | you | Your conference announcements |
| `list_conversations` | you | Your chat channels + DMs, newest first |
| `read_conversation` | you | Messages in one channel by id |
| `read_direct_messages` | you | Your 1:1 DM thread with a person |
| `chat_unread` | you | Your unread-message totals |
| `send_direct_message` | you ⚠️ | Send a 1:1 DM **as you** — gated behind `confirm=true` |
| `whoami` | you | Which backends are configured/reachable |

The programme tools work for anyone. The rest act **as you** and return only what
your account is already allowed to see. `send_direct_message` is the only tool
that writes: without `confirm=true` it returns a preview and sends nothing.

> **Using this from an agent?** [AGENTS.md](AGENTS.md) is a copy-and-use guide —
> client config, the full tool catalog with example calls, and guardrails — safe
> to hand to Claude / Cursor / Cline verbatim.

## How it works

The NeurIPS app is a React Native / Expo app. At sign-in it calls
`POST neurips.cc/api/mobile/request-tokens`, which returns a bundle of
credentials for several backends:

- **Algolia** — the attendee directory (`attendees-prod`) and events
  (`events-prod`). This is what powers search in the app.
- **Django REST** at `neurips.cc/api/mobile/...` — notifications, profile
  (token auth).
- **Stream Chat** (`getstream.io`) — every conversation: announcement channels,
  the "community" group chats, and 1:1 DMs. Authenticated with your per-user
  Stream JWT from the bundle; you can only see/act as yourself.
- **Firebase** — live profile sync + photos. (Not needed by this server.)

This server reuses the **Algolia search key**, **Django token**, and **Stream
chat token** from your own bundle. The Algolia search key is read-only and scoped server-side to
`visible:true`, so the directory tools can only ever return attendees who opted
to be visible — the server cannot widen that. Your credentials live only in your
local `.env` / bundle file (both gitignored).

The public programme comes from the open dataset at
`neurips.cc/static/virtual/data/neurips-<year>-orals-posters.json`.

## Quick start (local, stdio)

```bash
git clone https://github.com/toorcn/neurips-mcp
cd neurips-mcp
uv sync                 # or: pip install .

# programme-only, no credentials:
uv run neurips-mcp --transport stdio

# for attendee/notification tools, add your bundle (see docs/AUTH.md):
cp .env.example .env    # set NEURIPS_BUNDLE_FILE=./bundle.json
uv run python scripts/discover.py   # verify
```

Claude Desktop (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "neurips": {
      "command": "uv",
      "args": ["--directory", "/path/to/neurips-mcp", "run", "neurips-mcp"],
      "env": { "NEURIPS_BUNDLE_FILE": "/path/to/bundle.json" }
    }
  }
}
```

## Self-hosting (HTTP)

```bash
cp .env.example .env     # add your bundle/credentials
docker compose up -d     # serves MCP over streamable-HTTP on :8000
```

Endpoint: `http://<host>:8000/mcp`. Put it behind your own TLS/auth if you expose
it beyond localhost — it carries your session.

Without Docker: `uv run neurips-mcp --transport http --host 0.0.0.0 --port 8000`.

## Authentication

See **[docs/AUTH.md](docs/AUTH.md)**. In short: capture your `request-tokens`
response once, save it as `bundle.json`, point `NEURIPS_BUNDLE_FILE` at it.

## Ethics & terms

- **Your access only.** Use your own bundle; don't use someone else's.
- **Messaging is you, really you.** `send_direct_message` posts a real message
  from your account and opens a DM the recipient sees. It only fires with
  `confirm=true`; keep it that way and send only with your own deliberate
  go-ahead. Don't use it to spam or to message people who didn't ask to hear
  from you.
- **Visible attendees only.** Enforced by the search key, not just convention.
- **No bulk scraping.** Results are capped (`NEURIPS_MAX_RESULTS`) and requests
  throttled by default. Don't modify it to harvest the directory.
- **Respect the conference's terms.** Programmatic access may be against the app's
  or conference's terms of use; you are responsible for your use. Consider asking
  the organisers (`mobile-support@eventhosts.cc`) about an official API.
- **Privacy.** Don't republish attendees' personal data; delete cached data after
  the event.

MIT licensed. See [LICENSE](LICENSE).
