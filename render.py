"""Rich rendering helpers for the CLI."""

from __future__ import annotations

import json
from typing import Any

from rich import box
from rich.console import Console, Group
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from amplora.core.agent import AgentEvent

ACCENT = "#ff6a3d"
console = Console()

BANNER = Text.assemble(
    ("amplora", f"bold {ACCENT}"),
    ("  autonomous digital marketing agent", "dim"),
)


def status_badge(status: str) -> Text:
    colours = {
        "pass": "green",
        "ok": "green",
        "completed": "green",
        "executed": "green",
        "ready": "green",
        "warn": "yellow",
        "pending": "yellow",
        "dry_run": "yellow",
        "max_steps": "yellow",
        "fail": "red",
        "failed": "red",
        "rejected": "red",
        "blocker": "red",
    }
    return Text(f" {status.upper()} ", style=f"bold white on {colours.get(status, 'grey37')}")


def kv_table(data: dict[str, Any], title: str | None = None) -> Table:
    table = Table(box=box.SIMPLE_HEAVY, show_header=False, title=title, title_justify="left")
    table.add_column(style="dim")
    table.add_column()
    for key, value in data.items():
        table.add_row(str(key), value if isinstance(value, Text) else str(value))
    return table


def pretty_json(data: Any) -> str:
    return json.dumps(data, indent=2, default=str, ensure_ascii=False)


class EventPrinter:
    """Live, readable trace of an agent run."""

    def __init__(self, con: Console | None = None) -> None:
        self.console = con or console

    def __call__(self, event: AgentEvent) -> None:
        c = self.console
        if event.type == "run_started":
            c.print(Panel(Text(event.data["goal"]), title="Goal", border_style=ACCENT, box=box.ROUNDED))
        elif event.type == "thinking":
            c.print(Text(f"  step {event.step}  planning next action", style="dim"))
        elif event.type == "tool_call":
            args = json.dumps(event.data["arguments"], ensure_ascii=False, default=str)
            short = args if len(args) <= 140 else args[:140] + " …"
            c.print(Text.assemble(("  → ", ACCENT), (event.data["tool"], "bold"), "  ", (short, "dim")))
        elif event.type == "tool_result":
            d = event.data
            if d.get("approval_required"):
                c.print(
                    Text.assemble(
                        "    ",
                        status_badge("pending"),
                        f"  approval required: action {d.get('action_id')}",
                    )
                )
            elif d.get("ok"):
                keys = ", ".join(list(d.get("data") or {})[:6]) if isinstance(d.get("data"), dict) else ""
                c.print(Text.assemble("    ", status_badge("ok"), f"  {d['duration_ms']} ms  {keys}"))
            else:
                c.print(Text.assemble("    ", status_badge("failed"), f"  {d.get('error')}"))
        elif event.type == "final":
            usage = event.data.get("usage", {})
            footer = Text(
                f"{usage.get('input_tokens', 0):,} input tokens, {usage.get('output_tokens', 0):,} output tokens",
                style="dim",
            )
            c.print(
                Panel(
                    Group(Markdown(event.data.get("answer") or "_No answer_"), Text(""), footer),
                    title=Text.assemble("Result  ", status_badge(event.data.get("status", "completed"))),
                    border_style=ACCENT,
                    box=box.ROUNDED,
                )
            )
        elif event.type == "error":
            c.print(Text.assemble(status_badge("failed"), f"  {event.data.get('error')}"))
