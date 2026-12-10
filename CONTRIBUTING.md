# Contributing

Thanks for considering a contribution.

- **Bugs and security.** For security issues, contact the maintainer privately
  (GitHub profile) instead of opening a public issue.
- **Small fixes** — typo, docs, a small bug with a clear repro: open an issue
  or a pull request directly.
- **Larger changes** — new features, behavior changes: open an issue first
  with a short proposal, so we can agree on the approach before you spend
  time on it. The project's core value is its conservative defaults
  (localhost, read-only, no nested delegation); features that weaken them
  will need a strong argument and an opt-in switch.
- **Style.** Keep the code small and dependency-light; the scripts are
  self-contained `uv` scripts on purpose. Run
  `python3 -m py_compile a2a_bridge.py a2a_send.py` and test your change
  against a stub agent before submitting.
- Commits: imperative subject line, body explains *why*.
