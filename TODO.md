# TODO

Ideas and known gaps, roughly in priority order. Contributions welcome.

## Correctness & safety

- [ ] **Tests.** There are none yet. Highest value first: a smoke test with a
      stub "agent" (e.g. `/bin/echo` behind the AGENTS interface) that asserts
      the full send → execute → artifact round trip, plus rejection paths
      (bad token, cwd outside `A2A_ROOTS`, write mode while disabled, nested
      delegation).
- [ ] **Streaming.** Answers currently arrive as one artifact after the CLI
      finishes. Use the A2A streaming interface so long tasks report progress.
- [ ] **Audit log.** Append-only local log of task id, timestamp, cwd, mode
      and exit status. Task text should stay out by default (it may contain
      secrets).
- [ ] **Per-agent token scoping.** One shared bearer token today; give each
      bridge instance its own token so a leaked one does not unlock every agent.

## Ergonomics

- [ ] **Agent registry from config.** The `AGENTS` dict is compiled in. Load
      agent definitions (name, port, command lines) from
      `~/.config/a2a-bridge/agents.json` so adding a CLI needs no code edit.
- [ ] **Configurable concurrency.** `Semaphore(2)` is hard-coded; make it an
      env var (`A2A_MAX_CONCURRENT`).
- [ ] **CI.** GitHub Actions: lint (`ruff`) plus the smoke test above against
      a stub agent, on the pinned SDK version.

## Later / exploratory

- [ ] **Sandboxed execution.** Run the CLI in a container or bubblewrap
      namespace instead of trusting the read-only tool flags of each CLI.
- [ ] **mTLS** as an alternative to bearer tokens for multi-host setups —
      together with a documented decision about ever binding beyond loopback.
- [ ] **Push notifications** (`pushNotificationConfig`) for callers that do
      not want to poll `get_task`.
