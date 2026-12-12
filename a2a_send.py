#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["a2a-sdk[http-server]==1.4.1", "httpx"]
# ///
"""Send one task to a local A2A agent and print its answer.

Usage: a2a_send.py <agent-name> [--cwd DIR] [--write] "task text"   (or task text on stdin)
"""
import argparse, asyncio, os, sys, time, uuid
from pathlib import Path

import httpx
from google.protobuf import json_format
from a2a.client import ClientConfig, create_client
from a2a.types import CancelTaskRequest, GetTaskRequest, Message, Part, Role, SendMessageRequest, TaskState

# Agent name -> port; keep in sync with AGENTS in a2a_bridge.py
PORTS = {"claude": 9010}
DONE = {TaskState.TASK_STATE_COMPLETED, TaskState.TASK_STATE_FAILED,
        TaskState.TASK_STATE_CANCELED, TaskState.TASK_STATE_REJECTED,
        TaskState.TASK_STATE_INPUT_REQUIRED, TaskState.TASK_STATE_AUTH_REQUIRED}
DEADLINE_S = 1900


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("agent", choices=PORTS)
    ap.add_argument("task", nargs="?")
    ap.add_argument("--cwd", default=os.getcwd())
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    if os.environ.get("A2A_DEPTH"):
        sys.exit("a2a-send: refused, this process was itself started by an A2A task (no nested delegation)")
    text = a.task or sys.stdin.read()
    token = Path(os.environ.get("A2A_TOKEN_PATH",
                                Path.home() / ".config/a2a-bridge/token")).read_text().strip()
    http = httpx.AsyncClient(timeout=60, headers={"Authorization": f"Bearer {token}"})
    port = int(os.environ.get("A2A_PORT", PORTS[a.agent]))
    client = await create_client(f"http://127.0.0.1:{port}",
                                 client_config=ClientConfig(httpx_client=http, polling=True, streaming=False))
    req = SendMessageRequest(message=Message(role=Role.ROLE_USER, message_id=str(uuid.uuid4()),
                                             parts=[Part(text=text)]))
    json_format.ParseDict({"cwd": a.cwd, "mode": "write" if a.write else "read"}, req.metadata)
    task = None
    async for ev in client.send_message(req):
        if ev.HasField("task"):
            task = ev.task
    if task is None:
        sys.exit("a2a-send: server returned no task")
    print(f"a2a-send: task {task.id} on {a.agent}", file=sys.stderr)
    start, errors = time.monotonic(), 0
    try:
        while task.status.state not in DONE:
            if time.monotonic() - start > DEADLINE_S:
                sys.exit("a2a-send: deadline passed, task cancelled")
            await asyncio.sleep(3)
            try:
                task = await client.get_task(GetTaskRequest(id=task.id)); errors = 0
            except Exception as e:
                errors += 1
                if errors > 5:
                    sys.exit(f"a2a-send: lost contact with the server: {e}")
    finally:
        if task.status.state not in DONE:
            try:
                await client.cancel_task(CancelTaskRequest(id=task.id))
            except Exception:
                pass
    out = "\n".join(p.text for art in task.artifacts for p in art.parts if p.text)
    print(out)
    await http.aclose()
    sys.exit(0 if task.status.state == TaskState.TASK_STATE_COMPLETED else 1)


if __name__ == "__main__":
    asyncio.run(main())
