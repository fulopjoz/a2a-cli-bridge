"""Black-box tests: raw HTTP against the server, a2a_send.py as subprocess."""
import json, subprocess, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _request(url, data=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers,
                                  method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def _send(server, *args):
    return subprocess.run(
        ["uv", "run", "--script", str(ROOT / "a2a_send.py"), "claude", *args],
        env=server["env"], capture_output=True, text=True, timeout=120)


def test_agent_card_needs_no_token(server):
    status, body = _request(server["url"] + "/.well-known/agent-card.json")
    assert status == 200
    assert json.loads(body)["name"] == "claude"


def test_rpc_rejects_missing_token(server):
    status, body = _request(server["url"] + "/a2a", data=b"{}")
    assert status == 401
    assert "unauthorized" in body


def test_rpc_rejects_bad_token(server):
    status, body = _request(server["url"] + "/a2a", data=b"{}", token="x" * 48)
    assert status == 401


def test_round_trip_stub_agent(server):
    r = _send(server, "--cwd", str(server["work"]), "hello-roundtrip")
    assert r.returncode == 0, r.stderr + r.stdout
    assert "stub-says:" in r.stdout
    assert "hello-roundtrip" in r.stdout


def test_reject_cwd_outside_roots(server):
    r = _send(server, "--cwd", "/", "hello")
    assert r.returncode != 0
    assert "rejected: cwd missing or outside A2A_ROOTS" in r.stdout + r.stderr


def test_reject_write_mode(server):
    r = _send(server, "--write", "--cwd", str(server["work"]), "hello")
    assert r.returncode != 0
    assert "rejected: write mode is disabled" in r.stdout + r.stderr
