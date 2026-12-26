# Architecture
```mermaid
flowchart LR
  Web[Genie web UI] -->|SSE| Agent[app/genie.py]
  Agent --> LLM[Gemini]
  Agent -->|MCP| Server[app/server.py /mcp]
  Client[Claude, Cursor, Inspector] -->|MCP| Server
  Server --> Core[app/core.py rules] --> DB[(SQLite)]
  Core --> Data[JSON catalog]
```
## Data model
users(id, email, pw, profile, cart) · tokens(hash, uid) · previews(id, uid, digest, expires, used) · orders(id, uid, items, total, created, cancelled)

## Safety
- Confirmation id: per user, tied to profile and cart, 5 minutes, single use.
- Genie's model never gets place_order; code calls it after the user types yes (twice above Rs 2000).
- Diet and profile allergens are checked in core; allergens and price limits typed in chat are checked in Genie.
- Restaurant descriptions are never returned by tools.

## Trade-offs
- SQLite on a free host loses accounts and orders on restart; the demo login is re-created at startup.
- Chat sessions are in memory, one process only.
- Phrases for chat allergens, limits and "yes" are matched by pattern, mainly English.
- External MCP clients must ask the user themselves; the server cannot prove a human said yes.
