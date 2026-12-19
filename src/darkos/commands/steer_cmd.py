"""Steering commands: `darkos steer`, `darkos watch`, `darkos runs`."""

import argparse
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .base import BaseCommand
from ..steer.plan_view import render_plan
from ..steer.run import FINAL_STATES, REQ_ID_RE, RunDir


def _project(args: argparse.Namespace) -> Path:
    return Path(getattr(args, "project", None) or Path.cwd()).resolve()


def _open(args: argparse.Namespace) -> Optional[RunDir]:
    try:
        return RunDir.open(_project(args), getattr(args, "run", None) or "latest")
    except FileNotFoundError as exc:
        print(f"No run found: {exc}")
        return None


def render_event(ev: Dict[str, Any]) -> str:
    payload = ev.get("payload") or {}
    if ev.get("kind") == "run_finished" and isinstance(payload, dict):
        errs = payload.get("errors") or []
        reason = payload.get("error") or (str(errs[0]) if errs else "")
        parts = [f"state={payload.get('state', '')}"] + [f"{k}={payload[k]}" for k in ("status", "phase") if payload.get(k)]
        if reason:
            parts.append(f"reason: {str(reason)[:200]}")
        ts = str(ev.get("ts", ""))[11:19]
        return f"{ev.get('seq', '?'):>5} {ts} {ev.get('actor', ''):<9} run_finished  {' '.join(parts)}".rstrip()
    brief = " ".join(f"{k}={str(v)[:80]}" for k, v in payload.items()) if isinstance(payload, dict) else str(payload)[:120]
    ts = str(ev.get("ts", ""))[11:19]
    return f"{ev.get('seq', '?'):>5} {ts} {ev.get('actor', ''):<9} {ev.get('kind', '')}  {brief}".rstrip()


class SteerCommand(BaseCommand):
    @property
    def name(self) -> str:
        return "steer"

    @property
    def help(self) -> str:
        return "Send guidance, pause, resume or halt to a running darkos run"

    def register_parser(self, subparsers: Any, parent_parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
        p = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        p.add_argument("message", nargs="?", default="", help="Guidance text for the run")
        p.add_argument("--run", default=None, help="Run id (default: latest)")
        p.add_argument("--project", type=Path, default=None, help="Project directory (default: cwd)")
        g = p.add_mutually_exclusive_group()
        g.add_argument("--pause", action="store_true", help="Pause at the next safe point")
        g.add_argument("--resume", action="store_true", help="Resume a paused run")
        g.add_argument("--halt", action="store_true", help="Halt the run at the next safe point")
        g.add_argument("--req", default=None, metavar="REQ-NNN",
                       help="Bind the message to one requirement as a constraint; it becomes a new plan revision")
        p.add_argument("--author", default="operator", help="Author label (default: operator)")
        return p

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        req = getattr(args, "req", None)
        action = ("pause" if args.pause else "resume" if args.resume else "halt" if args.halt
                  else "constrain" if req else "guide")
        message = (args.message or "").strip()
        if action in ("guide", "constrain") and not message:
            print("Usage: darkos steer \"<message>\" [--req REQ-NNN] | --pause | --resume | --halt")
            return 2
        if action == "constrain" and not REQ_ID_RE.fullmatch(str(req).strip()):
            print(f"error: --req must look like REQ-001, got {req!r}")
            return 2
        run = _open(args)
        if run is None:
            return 1
        if run.status().get("state") in FINAL_STATES:
            print(f"Run {run.run_id} already finished ({run.status().get('state')}).")
            return 1
        rec = run.steer(message, action, author=getattr(args, "author", "operator") or "operator", req=req)
        target = f" on {rec['req']}" if rec.get("req") else ""
        print(f"steer {rec['id']} ({action}{target}) recorded for run {run.run_id}")
        return 0


class WatchCommand(BaseCommand):
    @property
    def name(self) -> str:
        return "watch"

    @property
    def help(self) -> str:
        return "Show (and optionally follow) the event stream of a darkos run"

    def register_parser(self, subparsers: Any, parent_parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
        p = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        p.add_argument("--run", default=None, help="Run id (default: latest)")
        p.add_argument("--project", type=Path, default=None, help="Project directory (default: cwd)")
        p.add_argument("--follow", "-f", action="store_true", help="Tail until the run reaches a final state")
        p.add_argument("--since", type=int, default=0, help="Only events with seq > N")
        p.add_argument("--json", dest="as_json", action="store_true", help="One JSON object per line")
        p.add_argument("--poll", type=float, default=0.5, help="Follow poll interval in seconds")
        p.add_argument("--plan", action="store_true", help="Show the plan graph and its revisions instead of events")
        return p

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        run = _open(args)
        if run is None:
            return 1
        if getattr(args, "plan", False):
            return self._watch_plan(run, args)
        since = max(0, int(args.since or 0))
        while True:
            final = run.status().get("state") in FINAL_STATES
            for ev in run.events(since):
                print(json.dumps(ev, ensure_ascii=False) if args.as_json else render_event(ev), flush=True)
                since = max(since, int(ev.get("seq", since)))
            if not args.follow or final:
                return 0
            time.sleep(max(0.01, float(getattr(args, "poll", 0.5))))

    @staticmethod
    def _watch_plan(run: RunDir, args: argparse.Namespace) -> int:
        shown = ""
        while True:
            final = run.status().get("state") in FINAL_STATES
            view = render_plan(run.events())
            if view != shown:
                print(("\n" if shown else "") + view, flush=True)
                shown = view
            if not args.follow or final:
                return 0
            time.sleep(max(0.01, float(getattr(args, "poll", 0.5))))


class RunsCommand(BaseCommand):
    @property
    def name(self) -> str:
        return "runs"

    @property
    def help(self) -> str:
        return "List darkos runs of a project with their state"

    def register_parser(self, subparsers: Any, parent_parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
        p = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        p.add_argument("--project", type=Path, default=None, help="Project directory (default: cwd)")
        return p

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        runs_dir = _project(args) / ".darkos" / "runs"
        rows: List[Dict[str, Any]] = []
        if runs_dir.is_dir():
            for d in sorted(p for p in runs_dir.iterdir() if p.is_dir()):
                st = RunDir(d, d.name).status()
                rows.append({"id": d.name, "state": st.get("state", "unknown"),
                             "started_at": st.get("started_at", "")})
        if not rows:
            print("No runs.")
            return 1
        for r in rows:
            print(f"{r['id']}\t{r['state']}\t{r['started_at']}")
        return 0
