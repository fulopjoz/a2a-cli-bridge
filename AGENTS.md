# a2a-cli-bridge

Minimal A2A bridge exposing local coding-agent CLIs — localhost-only,
token-authenticated, read-only by default. Two self-contained `uv run
--script` files; keep it that way: the project's core value is its small,
conservative surface.

## Agent skills

### Issue tracker

Issues are tracked in GitHub Issues via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The five canonical triage roles map to labels of the same name. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root, created lazily. See `docs/agents/domain.md`.
