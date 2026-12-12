"""Session fixture: launch a2a_bridge.py against a stub agent.

The bridge invokes `claude -p <task> ...`, so an executable shell script
named `claude` first on PATH intercepts every task without touching the
AGENTS registry. uv resolves the scripts' PEP 723 deps in the child
processes, so this suite needs only pytest.
"""
import os, secrets, socket, subprocess, time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PORT = 9410


@pytest.fixture(scope="session")
def server(tmp_path_factory):
    base = tmp_path_factory.mktemp("a2a")
    token_file = base / "token"
    token_file.write_text(secrets.token_hex(24))
    work = base / "work"
    work.mkdir()
    bin_dir = base / "bin"
    bin_dir.mkdir()
    stub = bin_dir / "claude"
    stub.write_text('#!/bin/sh\nprintf "stub-says:%s\\n" "$2"\n')
    stub.chmod(0o755)

    env = dict(os.environ)
    env.update(A2A_TOKEN_PATH=str(token_file), A2A_ROOTS=str(work),
               A2A_TIMEOUT_S="30", A2A_PORT=str(PORT),
               PATH=f"{bin_dir}:{env['PATH']}")
    env.pop("A2A_DEPTH", None)  # the client refuses to run under it

    log = base / "server.log"
    f = log.open("wb")
    try:
        proc = subprocess.Popen(
            ["uv", "run", "--script", str(ROOT / "a2a_bridge.py"), "claude"],
            env=env, stdout=f, stderr=subprocess.STDOUT)
    finally:
        f.close()
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"server exited early:\n{log.read_text()}")
        try:
            with socket.create_connection(("127.0.0.1", PORT), 1):
                break
        except OSError:
            time.sleep(0.3)
    else:
        proc.terminate()
        raise RuntimeError(f"server did not come up:\n{log.read_text()}")

    yield dict(url=f"http://127.0.0.1:{PORT}", token=token_file.read_text().strip(),
               env=env, work=work)

    proc.terminate()
    try:
        proc.wait(10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
