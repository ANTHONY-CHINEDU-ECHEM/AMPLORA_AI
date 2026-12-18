"""Amplora command line interface.

Every command is a single word, for example ``amplora run``, ``amplora campaign`` or
``amplora serve``. Run ``amplora`` with no arguments for the full list.
"""

from __future__ import annotations

import asyncio
import json
import shutil
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, TypeVar

import typer
import yaml
from rich import box
from rich.table import Table
from rich.text import Text

from amplora.cli.render import (
    ACCENT,
    BANNER,
    EventPrinter,
    console,
    kv_table,
    pretty_json,
    status_badge,
)
from amplora.config import SUPPORTED_PROVIDERS, Settings, get_settings, reset_settings_cache
from amplora.core.runtime import Amplora
from amplora.exceptions import AmploraError
from amplora.llm.factory import provider_status
from amplora.version import __version__

T = TypeVar("T")

app = typer.Typer(
    name="amplora",
    help="Amplora: an autonomous, provider-agnostic AI agent for digital marketing.",
    no_args_is_help=True,
    rich_markup_mode="rich",
    add_completion=False,
)

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
ProviderOpt = typer.Option(None, "--provider", "-p", help=f"One of: {', '.join(SUPPORTED_PROVIDERS)}")


@app.callback()
def main_callback() -> None:
    """Amplora: an autonomous, provider-agnostic AI agent for digital marketing."""
    reset_settings_cache()  # always read the current environment and .env file


# ============================================================================ helpers
def _settings(provider: str | None = None) -> Settings:
    settings = get_settings()
    if provider:
        if provider not in SUPPORTED_PROVIDERS:
            raise typer.BadParameter(f"unknown provider '{provider}'")
        settings = settings.model_copy(update={"provider": provider, "fallback_providers": []})
    return settings


def _runtime(provider: str | None = None) -> Amplora:
    try:
        return Amplora.from_settings(_settings(provider))
    except AmploraError as exc:
        console.print(Text.assemble(status_badge("failed"), f"  {exc}"))
        raise typer.Exit(code=2) from exc


def _run(factory: Callable[[Amplora], Awaitable[T]], provider: str | None = None) -> T:
    amp = _runtime(provider)

    async def main() -> T:
        try:
            return await factory(amp)
        finally:
            await amp.aclose()

    try:
        return asyncio.run(main())
    except AmploraError as exc:
        console.print(Text.assemble(status_badge("failed"), f"  {exc}"))
        raise typer.Exit(code=1) from exc


def _load_structured(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    data = yaml.safe_load(text) if path.suffix in {".yaml", ".yml"} else json.loads(text)
    if not isinstance(data, dict):
        raise typer.BadParameter(f"{path} must contain an object")
    return data


def _parse_pairs(pairs: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for pair in pairs:
        if "=" not in pair:
            raise typer.BadParameter(f"expected key=value, got '{pair}'")
        key, value = pair.split("=", 1)
        try:
            out[key] = json.loads(value)
        except json.JSONDecodeError:
            out[key] = value
    return out


# ============================================================================ setup
@app.command("version")
def version() -> None:
    """Print the installed version."""
    console.print(f"amplora {__version__}")


@app.command("init")
def init(
    directory: Path = typer.Argument(Path("."), help="Where to create the config files."),
    force: bool = typer.Option(False, "--force", help="Overwrite existing files."),
) -> None:
    """Create a starter .env and brand.yaml in DIRECTORY."""
    directory.mkdir(parents=True, exist_ok=True)
    templates = {".env": TEMPLATES / "env.example", "brand.yaml": TEMPLATES / "brand.example.yaml"}
    for name, source in templates.items():
        target = directory / name
        if target.exists() and not force:
            console.print(f"[dim]skip[/] {target} (exists; use --force to overwrite)")
            continue
        shutil.copyfile(source, target)
        console.print(f"[green]created[/] {target}")
    console.print("\nNext: set a provider key in .env, then run [bold]amplora doctor[/].")


@app.command("doctor")
def doctor() -> None:
    """Check configuration: providers, integrations, storage and safety switches."""
    settings = get_settings()
    console.print(BANNER)
    console.print(
        kv_table(
            {
                "version": __version__,
                "provider chain": " → ".join(settings.provider_chain()),
                "dry run": status_badge("pass" if settings.dry_run else "warn"),
                "auto approve": status_badge("warn" if settings.auto_approve else "pass"),
                "pii redaction": status_badge("pass" if settings.redact_pii else "warn"),
                "database": settings.resolved_database_url,
                "brand file": str(settings.brand_file or "not set (neutral defaults)"),
            },
            title="Runtime",
        )
    )
    table = Table(title="LLM providers", box=box.SIMPLE_HEAVY, title_justify="left")
    for col in ("provider", "model", "status", "in chain", "notes"):
        table.add_column(col)
    for row in provider_status(settings):
        table.add_row(
            row["name"],
            row["model"],
            status_badge("ready" if row["ready"] else "warn"),
            "yes" if row["active"] else "",
            "; ".join(row["issues"]),
        )
    console.print(table)
    from amplora.integrations.hub import IntegrationHub

    table = Table(title="Integrations", box=box.SIMPLE_HEAVY, title_justify="left")
    for col in ("connector", "mode", "configured", "missing"):
        table.add_column(col)
    for row in IntegrationHub(settings).status():
        table.add_row(
            row["label"],
            status_badge(row["mode"]),
            "yes" if row["configured"] else "no",
            ", ".join(row["missing"]),
        )
    console.print(table)
    chain_ready = all(r["ready"] for r in provider_status(settings) if r["name"] in settings.provider_chain())
    if not chain_ready:
        console.print("[yellow]The provider chain is not fully configured.[/]")
        raise typer.Exit(code=1)
    console.print("[green]All checks passed.[/]")


@app.command("providers")
def providers() -> None:
    """List supported LLM providers and whether each is ready."""
    table = Table(box=box.SIMPLE_HEAVY)
    for col in ("provider", "model", "status", "issues"):
        table.add_column(col)
    for row in provider_status(get_settings()):
        table.add_row(
            row["name"],
            row["model"],
            status_badge("ready" if row["ready"] else "warn"),
            "; ".join(row["issues"]),
        )
    console.print(table)


# ============================================================================ agent
@app.command("run")
def run(
    goal: str = typer.Argument(..., help="What you want done, in plain English."),
    provider: str | None = ProviderOpt,
    session: str | None = typer.Option(None, "--session", "-s", help="Continue a conversation."),
    max_steps: int | None = typer.Option(None, "--max-steps", min=1, max=50),
    output_json: bool = typer.Option(False, "--json", help="Print the full run as JSON."),
) -> None:
    """Give Amplora a goal; it plans, uses its skills and reports back."""
    printer = None if output_json else EventPrinter()
    result = _run(
        lambda amp: amp.run(goal, session_id=session, max_steps=max_steps, on_event=printer),
        provider,
    )
    if output_json:
        console.print_json(result.model_dump_json())
    elif result.pending_actions:
        console.print(
            f"\n[yellow]{len(result.pending_actions)} action(s) await approval.[/] "
            "Review them with [bold]amplora approvals[/]."
        )


@app.command("skills")
def skills_cmd(category: str | None = typer.Argument(None, help="Filter by category.")) -> None:
    """List every skill the agent can use."""
    from amplora.core.tools import default_registry

    registry = default_registry()
    table = Table(box=box.SIMPLE_HEAVY, title=f"{len(registry)} skills", title_justify="left")
    for col in ("category", "skill", "type", "description"):
        table.add_column(col, overflow="fold")
    for tool in registry.all({category} if category else None):
        kind = "publish" if tool.side_effect else ("AI" if tool.uses_llm else "compute")
        table.add_row(tool.category, f"[bold]{tool.name}[/]", kind, tool.description)
    console.print(table)


@app.command("describe")
def describe(name: str = typer.Argument(..., help="Skill name.")) -> None:
    """Show a skill's parameters (JSON Schema) and an example call."""
    from amplora.core.tools import default_registry

    try:
        info = default_registry().get(name).describe()
    except AmploraError as exc:
        console.print(f"[red]{exc}[/]")
        raise typer.Exit(code=1) from exc
    console.print(f"[bold {ACCENT}]{info['name']}[/]  [dim]{info['category']}[/]\n{info['description']}\n")
    console.print_json(json.dumps(info["parameters"]))
    if info["examples"]:
        console.print("\n[dim]Example arguments[/]")
        console.print_json(json.dumps(info["examples"][0]))


@app.command("invoke")
def invoke(
    name: str = typer.Argument(..., help="Skill name, e.g. seo_audit_page."),
    args_file: Path | None = typer.Argument(None, exists=True, help="JSON or YAML arguments file."),
    arg: list[str] = typer.Option([], "--arg", "-a", help="key=value (JSON values allowed)."),
    provider: str | None = ProviderOpt,
) -> None:
    """Run one skill directly with typed arguments."""
    arguments = _load_structured(args_file) if args_file else {}
    arguments |= _parse_pairs(arg)
    result = _run(lambda amp: amp.invoke(name, arguments), provider)
    if not result.ok:
        console.print(Text.assemble(status_badge("failed"), f"  {result.error}"))
        raise typer.Exit(code=1)
    typer.echo(pretty_json(result.model_dump(mode="json")))


# ============================================================================ workflows
@app.command("campaign")
def campaign(
    brief_file: Path = typer.Argument(..., exists=True, help="Campaign brief (YAML or JSON)."),
    provider: str | None = ProviderOpt,
    output: Path | None = typer.Option(None, "--output", "-o", help="Write the full plan as JSON."),
) -> None:
    """Campaign autopilot: turn a brief into a complete multi-channel plan."""
    brief = _load_structured(brief_file)
    with console.status("Planning campaign", spinner="dots"):
        result = _run(lambda amp: amp.invoke("plan_campaign", brief), provider)
    if not result.ok:
        console.print(Text.assemble(status_badge("failed"), f"  {result.error}"))
        raise typer.Exit(code=1)
    plan = result.data
    s = plan["strategy"]
    console.print(f"\n[bold {ACCENT}]{plan['name']}[/]  [dim]{plan['dates']['start']} to {plan['dates']['end']}[/]")
    console.print(
        kv_table(
            {
                "Big idea": s["big_idea"],
                "Key message": s["key_message"],
                "Objective": plan["objective"],
            }
        )
    )
    if plan["budget"]["plan"]:
        table = Table(title="Budget allocation", box=box.SIMPLE_HEAVY, title_justify="left")
        for col in ("channel", "spend", "share", "expected conv.", "eff. CPA"):
            table.add_column(col, justify="right" if col != "channel" else "left")
        for row in plan["budget"]["plan"]["allocation"]:
            table.add_row(
                row["channel"],
                f"{row['spend']:,.2f}",
                f"{row['share_pct']}%",
                f"{row['expected_conversions']:,.1f}",
                str(row["effective_cpa"]),
            )
        console.print(table)
    table = Table(title="KPI targets", box=box.SIMPLE_HEAVY, title_justify="left")
    table.add_column("metric")
    table.add_column("target")
    for k in s["kpis"]:
        table.add_row(k["metric"], k["target"])
    console.print(table)
    console.print(
        f"Calendar: {plan['calendar']['total_posts']} posts across "
        f"{', '.join(plan['calendar']['platforms'])}.  Assets: {', '.join(plan['assets']) or 'none'}."
    )
    console.print(f"Saved as campaign [bold]{plan['campaign_id']}[/].")
    if output:
        output.write_text(pretty_json(plan), encoding="utf-8")
        console.print(f"Full plan written to {output}")


@app.command("audit")
def audit(
    target: str = typer.Argument(..., help="URL or path to an HTML file."),
    keyword: str | None = typer.Option(None, "--keyword", "-k", help="Primary keyword."),
) -> None:
    """SEO and conversion audit of a page."""
    path = Path(target)
    args: dict[str, Any] = {"html": path.read_text(encoding="utf-8")} if path.exists() else {"url": target}

    async def both(amp: Amplora) -> tuple[Any, Any]:
        seo = await amp.invoke("seo_audit_page", {**args, "keyword": keyword})
        cro = await amp.invoke("audit_landing_page", args)
        return seo, cro

    seo, cro = _run(both)
    for label, result in (("SEO", seo), ("Conversion", cro)):
        if not result.ok:
            console.print(Text.assemble(status_badge("failed"), f"  {label}: {result.error}"))
            continue
        d = result.data
        grade = f"  grade {d['grade']}" if "grade" in d else ""
        table = Table(
            title=f"{label} audit  score {d['score']}/100{grade}",
            box=box.SIMPLE_HEAVY,
            title_justify="left",
        )
        for col in ("check", "status", "detail", "recommendation"):
            table.add_column(col, overflow="fold")
        for c in d["checks"]:
            table.add_row(c["label"], status_badge(c["status"]), c["detail"], c.get("recommendation") or "")
        console.print(table)


@app.command("analyse")
def analyse(
    csv_file: Path = typer.Argument(..., exists=True, help="Campaign performance CSV."),
    report: bool = typer.Option(False, "--report", help="Also write an HTML report."),
) -> None:
    """Analyse campaign performance data and surface insights."""

    async def go(amp: Amplora) -> Any:
        tool = "generate_performance_report" if report else "analyse_campaign_performance"
        args: dict[str, Any] = {"csv_path": str(csv_file)}
        if report:
            args["narrative"] = True
        return await amp.invoke(tool, args)

    result = _run(go)
    if not result.ok:
        console.print(Text.assemble(status_badge("failed"), f"  {result.error}"))
        raise typer.Exit(code=1)
    d = result.data
    o = d["overall"]
    console.print(
        kv_table(
            {k: o[k] for k in ("spend", "conversions", "cpa", "roas", "ctr", "cvr")},
            title="Overall",
        )
    )
    if "by_channel" in d:
        table = Table(title="By channel", box=box.SIMPLE_HEAVY, title_justify="left")
        for col in ("channel", "spend", "conv.", "CPA", "ROAS", "CTR"):
            table.add_column(col, justify="left" if col == "channel" else "right")
        for c in d["by_channel"]:
            table.add_row(
                c["channel"],
                f"{c['spend']:,.2f}",
                f"{c['conversions']:,.0f}",
                str(c["cpa"]),
                str(c["roas"]),
                str(c["ctr"]),
            )
        console.print(table)
    for insight in d.get("insights", []):
        console.print(f"[{ACCENT}]•[/] {insight}")
    if report:
        console.print(f"\nReport: {d['html_path']}")


# ============================================================================ approvals + schedule
@app.command("approvals")
def approvals(
    show_all: bool = typer.Option(False, "--all", help="Include decided actions."),
) -> None:
    """List publishing actions waiting for approval."""
    amp = _runtime()
    try:
        rows = amp.repo.list_actions(status=None if show_all else "pending")
    finally:
        amp.repo.close()
    if not rows:
        console.print("[green]Nothing awaiting approval.[/]")
        return
    table = Table(box=box.SIMPLE_HEAVY)
    for col in ("id", "tool", "status", "created", "summary"):
        table.add_column(col, overflow="fold")
    for r in rows:
        table.add_row(r["id"], r["tool"], status_badge(r["status"]), r["created_at"][:19], r["summary"])
    console.print(table)


@app.command("approve")
def approve(action_id: str = typer.Argument(...)) -> None:
    """Approve and execute a pending action."""
    result = _run(lambda amp: amp.approve(action_id))
    console.print(Text.assemble(status_badge(result["status"]), f"  {result['tool']}"))
    typer.echo(pretty_json(result["result"]))


@app.command("reject")
def reject(action_id: str = typer.Argument(...), reason: str = typer.Option("", "--reason")) -> None:
    """Reject a pending action."""
    amp = _runtime()
    try:
        result = amp.reject(action_id, reason)
    except AmploraError as exc:
        console.print(f"[red]{exc}[/]")
        raise typer.Exit(code=1) from exc
    finally:
        amp.repo.close()
    console.print(Text.assemble(status_badge(result["status"]), f"  {result['tool']}"))


@app.command("schedule")
def schedule() -> None:
    """Show scheduled social posts."""
    amp = _runtime()
    try:
        rows = amp.repo.list_scheduled()
    finally:
        amp.repo.close()
    if not rows:
        console.print("No scheduled posts.")
        return
    table = Table(box=box.SIMPLE_HEAVY)
    for col in ("id", "channel", "when (UTC)", "status", "content"):
        table.add_column(col, overflow="fold")
    for r in rows:
        table.add_row(
            r["id"],
            r["channel"],
            r["scheduled_for"][:16],
            status_badge(r["status"]),
            r["content"][:90],
        )
    console.print(table)


@app.command("publish")
def publish() -> None:
    """Publish every scheduled post that is due now."""
    outcomes = _run(lambda amp: amp.publish_due_posts())
    console.print(f"{len(outcomes)} post(s) processed.")
    for o in outcomes:
        console.print(Text.assemble(status_badge(o["status"]), f"  {o['id']}"))


# ============================================================================ server
@app.command("serve")
def serve(
    host: str = typer.Option("127.0.0.1", "--host"),
    port: int = typer.Option(8000, "--port"),
    reload: bool = typer.Option(False, "--reload", help="Auto-reload on code changes."),
) -> None:
    """Start the REST API and web dashboard."""
    import uvicorn

    console.print(BANNER)
    console.print(f"Dashboard  http://{host}:{port}\nAPI docs   http://{host}:{port}/docs\n")
    uvicorn.run(
        "amplora.api.app:app_factory",
        factory=True,
        host=host,
        port=port,
        reload=reload,
        log_level="info",
    )


if __name__ == "__main__":  # pragma: no cover
    app()
