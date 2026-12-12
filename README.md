# a2a-cli-bridge

Expose local coding-agent CLIs (Claude Code, or any headless agent CLI) as
[Agent2Agent (A2A)](https://a2a-protocol.org) servers — **localhost-only,
token-authenticated, read-only by default**.

Two small scripts (~220 lines total):

- `a2a_bridge.py` — an A2A server that runs one agent CLI headless per task
- `a2a_send.py` — a client that sends a task and prints the final answer

The point is safe agent-to-agent delegation on one machine: one agent (or you,
from a shell) asks another to review code, answer a question, or propose a
patch, and gets text back — with the dangerous parts (network exposure,
write access, unbounded delegation) off unless explicitly enabled.

## Why

Multi-agent setups usually give every agent everything: network-reachable
endpoints, write access, recursive delegation. This bridge takes the opposite
stance. The security posture is the contract:

- **Loopback only.** Binds `127.0.0.1`; nothing listens on the network.
- **Bearer token.** Every request is authenticated; the token is generated
  per install and lives outside the repo.
- **Read-only by default.** The wrapped CLI runs with read-only tools; write
  mode is a server-side opt-in (`A2A_ALLOW_WRITE=1`) the caller cannot flip.
- **No nested delegation.** A task started by the bridge cannot delegate
  again (enforced via an environment marker), so agent loops cannot arise.
- **Constrained working directory.** Tasks run only under the roots you
  configure (`A2A_ROOTS`, default: your home and `/tmp`).
- **Bounded execution.** Per-task timeout, concurrency semaphore, and capped
  output size.

## Security

- **Treat all task input as untrusted.** Task text is relayed to a coding
  agent that can run commands on your machine; prompt injection in a task can
  become command execution. Do not feed the bridge content from untrusted
  sources.
- **Run under a dedicated low-privilege OS user.** The wrapped agent's
  filesystem and network reach is the real security boundary — the bridge
  narrows the interface, not the agent's own capabilities.
- **Keep it on loopback.** Do not expose the server on a network interface;
  the [A2A specification](https://github.com/a2aproject/A2A) mandates TLS and
  per-request authentication for production deployments — this bridge
  deliberately stays single-host instead.
- **No credential pass-through.** Never put API keys or session tokens in
  task text; in-band credentials traveling through agent chains are exposed
  at every hop.
- **Prefer the agent's own approval flow** for destructive actions over
  blanket auto-approval modes.
- **Reporting.** Please report security issues privately to the maintainer
  (see the GitHub profile), not in public issues.

## Install

Requires Python ≥ 3.10 and [uv](https://docs.astral.sh/uv/). The scripts carry
their own dependencies (`a2a-sdk` 1.4.1, `uvicorn`, `httpx`), so there is
nothing to install beyond copying the files:

```sh
git clone https://github.com/fulopjoz/a2a-cli-bridge.git
cd a2a-cli-bridge
```

Generate the shared bearer token (never commit it):

```sh
mkdir -p ~/.config/a2a-bridge
head -c 32 /dev/urandom | base64 > ~/.config/a2a-bridge/token
chmod 600 ~/.config/a2a-bridge/token
```

## Usage

### Run a bridge

```sh
./a2a_bridge.py claude          # serves A2A on 127.0.0.1:9010
```

As a systemd user unit (template in [`systemd/`](systemd/)). The unit runs the
scripts from `~/.local/share/a2a-bridge/`, and this also puts `a2a-send` on
your `PATH`:

```sh
mkdir -p ~/.local/share/a2a-bridge ~/.local/bin
cp a2a_bridge.py a2a_send.py ~/.local/share/a2a-bridge/
ln -sf ~/.local/share/a2a-bridge/a2a_send.py ~/.local/bin/a2a-send
cp systemd/a2a-bridge@.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now a2a-bridge@claude
```

### Send a task

```sh
./a2a_send.py claude "Review src/auth.py for time-of-check-to-time-of-use bugs. Return findings as a list."
./a2a_send.py claude --cwd ~/projects/myapp "Summarize the architecture of this repo."
```

After the systemd install above, `a2a-send` works the same way from anywhere.

Exit code 0 means the task completed; the agent's final answer is printed to
stdout. `--write` requests write mode (rejected unless the server enables it).

### Add another CLI

Edit the `AGENTS` dict in `a2a_bridge.py` — each entry is a port plus two
command-line builders (read-only and write mode) — and add the matching port
to `PORTS` in `a2a_send.py`. Any CLI that takes a task on the command line,
or stdin, and prints its answer works.

### Configuration

| Setting | Default | Meaning |
|---|---|---|
| `A2A_TIMEOUT_S` | `1800` | Per-task timeout |
| `A2A_ALLOW_WRITE` | off | `1` enables write-mode tasks |
| `A2A_ROOTS` | `~:/tmp` | Colon-separated allowed task working directories |
| `A2A_TOKEN_PATH` | `~/.config/a2a-bridge/token` | Bearer token file (min 32 chars) |
| `A2A_PORT` | from the `AGENTS` entry | Port override (server and client) |

`GET /.well-known/agent-card.json` needs no token and answers only while the
server is up — use it as a health endpoint for monitoring probes.

### Tests

```sh
uv run --with pytest pytest tests/ -q
```

The suite launches the server against a stub agent (a shell script on
`PATH`), so it needs only `uv` and runs no real CLI.

## Background

This tool implements the Agent2Agent (A2A) protocol, an open protocol for
agent-to-agent interoperability announced by Google in April 2025 and donated
to the Linux Foundation in June 2025, where it is now developed as the
vendor-neutral Agent2Agent project
([a2a-protocol.org](https://a2a-protocol.org),
[a2aproject/A2A](https://github.com/a2aproject/A2A)). The protocol
specification and the official Python SDK (`a2a-sdk`) are Apache-2.0; this
bridge is built directly on that SDK.

Other projects expose coding-agent CLIs over A2A as well — this bridge
targets the opposite case: single-host delegation with conservative defaults.

| Project | What it optimizes for |
|---|---|
| [`a2a-serve`](https://github.com/a2aproject/a2a-serve) *(official)* | Reach — messengers, team sharing, public URLs |
| [`a2acode`](https://github.com/kanywst/a2acode) | Output fidelity — rich structured results |
| [`coding-agent-a2a`](https://github.com/casabre/coding-agent-a2a) | Protocol breadth — A2A and MCP together |
| **a2a-cli-bridge** *(this repo)* | Safety defaults — loopback-only, bearer token, read-only, no nested delegation |

## Limitations

- Answers arrive as one artifact after the CLI exits — no streaming yet.
- No multi-host support by design; remote use means putting TLS and
  authentication in front yourself, which this project deliberately does not
  attempt.
- One shared token for all bridge instances.
- See [`TODO.md`](TODO.md) for the full list.

## Contributing

Issues and pull requests welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).
By participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).

## License

[MIT](LICENSE) © Jozef Fulop
