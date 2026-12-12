#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["a2a-sdk[http-server]==1.4.1", "uvicorn"]
# ///
"""A2A server that runs one local coding-agent CLI headless per task.

Usage: a2a_bridge.py <agent-name>

Localhost only, bearer token from ~/.config/a2a-bridge/token,
read-only tools by default (write mode must be enabled on the server).
"""
import asyncio, hmac, os, signal, sys
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
from a2a.server.agent_execution.agent_executor import AgentExecutor
from a2a.server.agent_execution.context import RequestContext
from a2a.server.events.event_queue import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks.inmemory_task_store import InMemoryTaskStore
from a2a.server.tasks.task_updater import TaskUpdater
from a2a.types import (AgentCapabilities, AgentCard, AgentInterface, AgentSkill,
                       Part, Task, TaskState, TaskStatus)

# One entry per CLI you want to expose. The first element of the tuple is the
# port; the two lambdas build the read-only and write-mode command lines for a
# task text `t`. Adapt them to any headless agent CLI you use.
AGENTS = {
    "claude": dict(port=9010, desc="Claude Code, headless (claude -p)",
                   ro=lambda t: ["claude", "-p", t, "--tools", "Read,Grep,Glob",
                                  "--strict-mcp-config", "--no-session-persistence"],
                   rw=lambda t: ["claude", "-p", t, "--permission-mode", "acceptEdits"]),
    # Example second agent — copy, rename and adjust the command lines:
    # "other": dict(port=9011, desc="Any other headless coding-agent CLI",
    #               ro=lambda t: ["other-agent", "--print", "--read-only", t],
    #               rw=lambda t: ["other-agent", "--print", t]),
}
TIMEOUT_S = int(os.environ.get("A2A_TIMEOUT_S", "1800"))
MAX_OUT = 200_000
ALLOW_WRITE = os.environ.get("A2A_ALLOW_WRITE") == "1"
TOKEN = Path(os.environ.get("A2A_TOKEN_PATH",
                            Path.home() / ".config/a2a-bridge/token")).read_text().strip()
if len(TOKEN) < 32:
    sys.exit("a2a-bridge: token missing or too short")
ROOTS = [Path(p).expanduser().resolve() for p in
         os.environ.get("A2A_ROOTS", f"{Path.home()}:/tmp").split(":")]
PREFIX = "Task delegated by another local agent over A2A. Answer with the final result only.\n\n"
WORKDIR = Path.home() / "a2a-work"


class CliExecutor(AgentExecutor):
    def __init__(self, spec):
        self.spec, self.procs, self.sem = spec, {}, asyncio.Semaphore(2)

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        await event_queue.enqueue_event(Task(
            id=context.task_id, context_id=context.context_id,
            status=TaskStatus(state=TaskState.TASK_STATE_SUBMITTED), history=[context.message]))
        up = TaskUpdater(event_queue=event_queue, task_id=context.task_id, context_id=context.context_id)
        text = context.get_user_input().strip()
        meta = context.metadata or {}
        write = meta.get("mode") == "write"
        raw = meta.get("cwd") or str(WORKDIR)
        cwd = Path(raw).expanduser().resolve() if isinstance(raw, str) else Path("/nonexistent")
        cwd_ok = cwd.is_dir() and any(cwd == r or r in cwd.parents for r in ROOTS)
        if not text or (write and not ALLOW_WRITE) or not cwd_ok:
            why = ("empty task" if not text else "write mode is disabled on this server"
                   if write and not ALLOW_WRITE else f"cwd missing or outside A2A_ROOTS: {cwd}")
            await up.add_artifact(parts=[Part(text=f"rejected: {why}")], name="error", last_chunk=True)
            await up.failed()
            return
        argv = (self.spec["rw"] if write else self.spec["ro"])(PREFIX + text)
        env = dict(os.environ, A2A_DEPTH="1")  # the child must not delegate again
        async with self.sem:
            await up.start_work()
            proc = await asyncio.create_subprocess_exec(
                *argv, cwd=str(cwd), env=env, stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, start_new_session=True)
            self.procs[context.task_id] = proc
            try:
                out, err = await asyncio.wait_for(proc.communicate(), TIMEOUT_S)
                ok, note = proc.returncode == 0, f"exit code {proc.returncode}"
            except asyncio.TimeoutError:
                await self._kill(proc); out, err, ok, note = b"", b"", False, f"timed out after {TIMEOUT_S}s"
            except asyncio.CancelledError:
                await self._kill(proc); raise
            finally:
                self.procs.pop(context.task_id, None)
        body = out.decode(errors="replace")[-MAX_OUT:].strip()
        if not ok:
            body = f"{note}\n{err.decode(errors='replace')[-2000:]}\n{body}".strip()
        await up.add_artifact(parts=[Part(text=body or "(no output)")], name="response", last_chunk=True)
        await (up.complete() if ok else up.failed())

    @staticmethod
    async def _kill(proc):
        for sig in (signal.SIGTERM, signal.SIGKILL):
            if proc.returncode is not None:
                return
            try:
                os.killpg(proc.pid, sig)
            except ProcessLookupError:
                return
            try:
                await asyncio.wait_for(proc.wait(), 5)
            except asyncio.TimeoutError:
                pass

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        proc = self.procs.get(context.task_id)
        if proc:
            await self._kill(proc)
        await TaskUpdater(event_queue=event_queue, task_id=context.task_id,
                          context_id=context.context_id).cancel()


class Auth(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        if request.url.path.startswith("/.well-known/") or \
                hmac.compare_digest(request.headers.get("authorization", ""), f"Bearer {TOKEN}"):
            return await call_next(request)
        return JSONResponse({"error": "unauthorized"}, status_code=401)


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else ""
    if name not in AGENTS:
        sys.exit(f"usage: a2a_bridge.py {'|'.join(AGENTS)}")
    spec = AGENTS[name]
    port = int(os.environ.get("A2A_PORT", spec["port"]))
    WORKDIR.mkdir(exist_ok=True)
    card = AgentCard(
        name=name, description=spec["desc"], version="0.1.0",
        capabilities=AgentCapabilities(streaming=False, push_notifications=False),
        default_input_modes=["text/plain"], default_output_modes=["text/plain"],
        skills=[AgentSkill(id="task", name="Run a task", tags=["code", "research"],
                           description="Runs one self-contained task and returns the final answer as text. "
                                       "Read-only tools unless the server allows write mode.")],
        supported_interfaces=[AgentInterface(protocol_binding="JSONRPC", protocol_version="1.0",
                                             url=f"http://127.0.0.1:{port}/a2a")])
    handler = DefaultRequestHandler(agent_executor=CliExecutor(spec), task_store=InMemoryTaskStore(),
                                    agent_card=card)
    app = Starlette(routes=[*create_agent_card_routes(agent_card=card),
                            *create_jsonrpc_routes(request_handler=handler, rpc_url="/a2a")])
    app.add_middleware(Auth)
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="info")


if __name__ == "__main__":
    main()
