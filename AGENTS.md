# AGENTS.md — neurips-mcp

Copy-and-use guide for AI agents (Claude, Cursor, Cline, custom MCP clients) that
want to use **neurips-mcp**, an unofficial MCP server for the NeurIPS conference
app. Every tool is read-only except `send_direct_message`, which is gated behind
`confirm=true` (see Guardrails).

This file is safe to hand to an agent verbatim. It describes what the server
exposes and how to call it. It contains **no credentials** — those stay in the
operator's local `.env` / bundle file.

---

## 1. Wire it up

### stdio (Claude Desktop, Cursor, Cline, Claude Code)

Add this to your MCP client config (e.g. `claude_desktop_config.json`, Cursor
`mcp.json`, or `.mcp.json`):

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

- Drop the `env` line to run **programme-only** (papers tools, no sign-in needed).
- `NEURIPS_BUNDLE_FILE` points at your own `request-tokens` bundle — see
  [docs/AUTH.md](docs/AUTH.md). Without it, the directory/events/notification
  tools return a "not configured" message instead of data.

### HTTP (self-hosted)

```json
{
  "mcpServers": {
    "neurips": { "url": "http://localhost:8000/mcp" }
  }
}
```

Start it with `docker compose up -d` or
`uv run neurips-mcp --transport http --host 0.0.0.0 --port 8000`.

---

## 2. Tools

Call tools exactly as named. `Auth` = "you" means it needs the operator's bundle
and acts **as that user**, returning only what their account may already see.

| Tool | Auth | Arguments | Returns |
|------|------|-----------|---------|
| `search_papers` | — | `query` (str), `limit` (int, opt) | Programme entries matching title/author/abstract/topic |
| `get_paper` | — | `paper_id` (str) | One programme entry |
| `programme_stats` | — | — | Count of loaded programme entries |
| `search_attendees` | you | `query` (str, opt), `affiliation` (str, opt), `limit` (int, opt) | Visible attendees: name, affiliation, country, pronouns |
| `get_attendee` | you | `attendee_id` (str) | One attendee by objectID / user_id |
| `directory_stats` | you | — | Count of visible attendees |
| `search_events` | you | `query` (str), `limit` (int, opt) | Events: title, type, speakers, room, start time, day |
| `list_notifications` | you | `page` (int, opt) | Your conference announcements |
| `list_conversations` | you | `limit` (int, opt) | Your chat channels + DMs, newest first, with last-message preview |
| `read_conversation` | you | `channel_id` (str), `limit` (int, opt) | Recent messages in one channel (group or DM) |
| `read_direct_messages` | you | `attendee` (str), `limit` (int, opt) | Your 1:1 DM thread with a person (`exists:false` if none; nothing created) |
| `chat_unread` | you | — | Your unread-message totals |
| `send_direct_message` | you ⚠️ | `attendee` (str), `text` (str), `confirm` (bool) | Send a 1:1 DM **as you**. Returns a preview and sends nothing unless `confirm=true` |
| `whoami` | you | — | Which backends are configured/reachable |

`attendee` for the DM tools is an attendee `objectID` / `user_id` (resolved via
the directory) **or** a Stream user id directly (e.g. `jack-min-ong-he-him`).

### Example calls

```jsonc
// Papers — works for anyone
search_papers({ "query": "diffusion", "limit": 5 })
get_paper({ "paper_id": "<objectID>" })

// Directory — needs your bundle; visible attendees only
search_attendees({ "query": "Bengio" })
search_attendees({ "affiliation": "DeepMind", "limit": 10 })

// Events & notifications
search_events({ "query": "agents" })
list_notifications({ "page": 1 })

// Chat (read)
list_conversations({ "limit": 20 })
read_direct_messages({ "attendee": "jack-min-ong-he-him" })
read_conversation({ "channel_id": "<id from list_conversations>" })
chat_unread({})

// Chat (write) — two-step by design:
// 1) preview (no confirm) returns what WOULD be sent, sends nothing
send_direct_message({ "attendee": "120923", "text": "Hey, coffee at NeurIPS?" })
// 2) only after the operator says yes, re-call with confirm:true
send_direct_message({ "attendee": "120923", "text": "Hey, coffee at NeurIPS?", "confirm": true })

// Sanity check
whoami({})
```

---

## 3. How an agent should use it

- **Start with `whoami`** if you're unsure what's available — it tells you whether
  directory/event tools are wired up.
- **Fan out, then synthesize.** A good pattern: one user goal → `search_papers`
  + `search_attendees` + `search_events` → combine into an agenda/answer. Don't
  make the user run three separate queries.
- **Times are per the conference timezone**; `search_events` returns a unix
  `start_time` plus a `day` label — format them for the user.
- **Paginate deliberately.** Results are capped (`NEURIPS_MAX_RESULTS`); ask a
  narrower query rather than looping to pull everything.

## 4. Guardrails (do not work around these)

- **Almost everything is read-only.** The one write tool is
  `send_direct_message`. Never call it with `confirm=true` unless the operator
  has, in this session, explicitly told you to send *that* message to *that*
  person. The preview (no `confirm`) is for showing them what you'd send; wait
  for their go-ahead. Never batch-message, never cold-DM strangers, never send
  on a schedule or on anyone's behalf but the operator's.
- **Visible attendees only.** The Algolia key is scoped server-side to
  `visible:true`; you cannot see attendees who opted out. Don't try.
- **The operator's access only.** You are acting as the signed-in user. Don't use
  it to impersonate or to collect data on people beyond answering the operator's
  own question.
- **No bulk harvesting / republishing.** Don't dump the directory or repost
  attendees' personal data. Treat anything you retrieve as the operator's private
  session data.
- **Respect the conference's terms.** Programmatic access may conflict with the
  app's terms of use; the operator is responsible for their use.

See the README's **Ethics & terms** for the full statement.
