# TODO

Small on purpose: two scripts, conservative defaults. Work is tracked in
[GitHub Issues](https://github.com/fulopjoz/a2a-cli-bridge/issues); this file
is the overview. Research-grounded decisions behind it: 2026-12-10 review of
every item against the pinned a2a-sdk 1.4.1, the A2A spec v1.0.1, and the
sibling projects' issue trackers.

## Next

- [ ] #1 Tests — stub-agent round trip, auth/cwd/write-mode rejections
      (unblocks everything below)
- [ ] #2 CI — ruff (Pyflakes only) + pytest via setup-uv
- [ ] #3 Streaming (SSE) — one-line card flag, the SDK does the rest
- [ ] #3 `A2A_MAX_CONCURRENT` env var
- [ ] #3 Client deadline derived from `A2A_TIMEOUT_S`
- [ ] #4 Per-agent bearer tokens
- [ ] #5 Opt-in audit log (task id, timestamp, cwd, mode, exit status —
      never task text)
- [ ] #6 Graceful shutdown kills running child CLIs

Net growth when all land: ~30 lines on 228, plus tests and CI.

## Deferred

- Agent registry from `~/.config/a2a-bridge/agents.json` (~30 lines; would
  retire the hand-synced `PORTS` dict in `a2a_send.py`). The largest remaining
  growth item — revisit when someone other than the author wraps a second CLI.

## Won't do, by design

> Sandboxed execution (containers/bubblewrap) and mTLS / non-loopback binding
> conflict with this project's stance: the OS user the bridge runs under is
> the real security boundary, and remote use means putting TLS in front
> yourself (reverse proxy). Push-notification webhooks serve disconnected /
> mobile / serverless callers that this single-host tool doesn't have; poll
> `get_task` or use `message/stream`. Per-CLI token-by-token streaming would
> require parsing each CLI's NDJSON output — a per-agent config surface this
> project won't carry; SSE transport streaming (task state over
> `message/stream`) is supported instead.
