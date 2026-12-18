"""REST API, CLI, configuration and repository hygiene."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from typer.testing import CliRunner

from amplora.api.app import create_app
from amplora.cli.main import app as cli
from amplora.config import Settings
from amplora.core.runtime import Amplora

ROOT = Path(__file__).resolve().parents[1]
runner = CliRunner()


# ----------------------------------------------------------------------------- API
def test_health_and_info(client: TestClient) -> None:
    assert client.get("/health").json()["status"] == "ok"
    info = client.get("/api/v1/info").json()
    assert info["skills"] == 45 and info["dry_run"] is True
    response = client.get("/health")
    assert "X-Request-ID" in response.headers and response.headers["X-Content-Type-Options"] == "nosniff"


def test_skills_catalogue(client: TestClient) -> None:
    skills = client.get("/api/v1/skills").json()
    assert len(skills) == 45
    assert client.get("/api/v1/skills?category=seo").json()[0]["category"] == "seo"
    assert client.get("/api/v1/skills/allocate_budget").json()["examples"]
    assert client.get("/api/v1/skills/nope").status_code == 404


def test_invoke_skill_and_validation_errors(client: TestClient) -> None:
    ok = client.post(
        "/api/v1/skills/funnel_analysis/invoke",
        json={"arguments": {"stages": [{"name": "a", "count": 100}, {"name": "b", "count": 10}]}},
    ).json()
    assert ok["ok"] and ok["data"]["overall_conversion"] == 0.1
    bad = client.post("/api/v1/skills/funnel_analysis/invoke", json={"arguments": {}}).json()
    assert not bad["ok"] and "invalid arguments" in bad["error"]


def test_agent_run_and_stream(client: TestClient) -> None:
    run = client.post("/api/v1/agent/run", json={"goal": "Score these subject lines: Spring is here"}).json()
    assert run["status"] == "completed"
    assert client.get(f"/api/v1/runs/{run['id']}").json()["goal"].startswith("Score")
    with client.stream("POST", "/api/v1/agent/stream", json={"goal": "Write social posts about spring"}) as r:
        body = "".join(r.iter_text())
    events = re.findall(r"^event: (\w+)$", body, re.M)
    assert events[0] == "run_started" and events[-1] == "final" and "tool_call" in events
    assert client.post("/api/v1/agent/run", json={"goal": "x"}).status_code == 422
    assert client.get("/api/v1/runs/missing").status_code == 404


def test_approval_flow(client: TestClient) -> None:
    queued = client.post(
        "/api/v1/skills/publish_social_post/invoke",
        json={"arguments": {"channel": "linkedin", "text": "Hello"}},
    ).json()
    assert queued["approval_required"]
    pending = client.get("/api/v1/actions?status=pending").json()
    assert [a["id"] for a in pending] == [queued["action_id"]]
    done = client.post(f"/api/v1/actions/{queued['action_id']}/approve").json()
    assert done["status"] == "executed"
    again = client.post(f"/api/v1/actions/{queued['action_id']}/approve")
    assert again.status_code == 400


def test_campaign_endpoints(client: TestClient) -> None:
    result = client.post("/api/v1/campaigns", json={"product": "Bootcamp", "budget": 3000, "weeks": 2}).json()
    assert result["ok"], result
    cid = result["data"]["campaign_id"]
    assert client.get(f"/api/v1/campaigns/{cid}").json()["plan"]["name"]
    assert client.get("/api/v1/artifacts?kind=campaign_plan").json()


def test_analytics_upload(client: TestClient, sample_csv: Path) -> None:
    with sample_csv.open("rb") as fh:
        report = client.post("/api/v1/analytics/upload", files={"file": ("d.csv", fh, "text/csv")}).json()
    assert report["rows"] == 140 and report["artifact_id"]


def test_brand_memory_and_integrations(client: TestClient) -> None:
    brand = client.get("/api/v1/brand").json()
    assert brand["name"] == "Kestrel Data School"
    brand["name"] = "Renamed"
    assert client.put("/api/v1/brand", json=brand).json()["name"] == "Renamed"
    client.post("/api/v1/memory", json={"text": "Evening webinars work best"})
    assert client.get("/api/v1/memory?q=webinars").json()[0]["text"].startswith("Evening")
    assert len(client.get("/api/v1/integrations").json()) == 9
    assert len(client.get("/api/v1/providers").json()) == 7


def test_dashboard_served(client: TestClient) -> None:
    page = client.get("/")
    assert page.status_code == 200 and "Amplora" in page.text
    assert client.get("/static/app.js").status_code == 200


def test_api_key_enforced(settings: Settings) -> None:
    amp = Amplora(settings.model_copy(update={"api_key": SecretStr("s3cret")}))  # closed by the app lifespan
    with TestClient(create_app(amp)) as c:
        assert c.get("/health").status_code == 200
        assert c.get("/api/v1/info").status_code == 401
        assert c.get("/api/v1/info", headers={"X-API-Key": "wrong"}).status_code == 401
        assert c.get("/api/v1/info", headers={"X-API-Key": "s3cret"}).status_code == 200


# ----------------------------------------------------------------------------- CLI
def test_cli_version_and_skills() -> None:
    assert "amplora" in runner.invoke(cli, ["version"]).output
    out = runner.invoke(cli, ["skills", "seo"], env={"COLUMNS": "200"}).output
    assert "seo_audit_page" in out and "plan_campaign" not in out


def test_cli_invoke_and_describe(tmp_path: Path) -> None:
    result = runner.invoke(cli, ["invoke", "allocate_budget", str(ROOT / "examples/params/allocate_budget.json")])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["data"]["allocated"] == pytest.approx(10000, abs=1)
    result = runner.invoke(
        cli,
        [
            "invoke",
            "funnel_analysis",
            "-a",
            'stages=[{"name":"a","count":10},{"name":"b","count":5}]',
        ],
    )
    assert result.exit_code == 0 and '"overall_conversion": 0.5' in result.output
    assert runner.invoke(cli, ["describe", "ab_sample_size"]).exit_code == 0
    assert runner.invoke(cli, ["describe", "nope"]).exit_code == 1


def test_cli_run_campaign_audit_analyse(tmp_path: Path, sample_csv: Path) -> None:
    run = runner.invoke(cli, ["run", "Score these subject lines: Spring is here", "--json"])
    assert run.exit_code == 0 and '"status": "completed"' in run.output.replace(":  ", ": ")
    out = tmp_path / "plan.json"
    camp = runner.invoke(cli, ["campaign", str(ROOT / "examples/campaign_brief.yaml"), "-o", str(out)])
    assert camp.exit_code == 0, camp.output
    assert json.loads(out.read_text())["calendar"]["total_posts"] > 0
    audit = runner.invoke(
        cli,
        ["audit", str(ROOT / "examples/sample_page.html"), "-k", "data analytics bootcamp"],
        env={"COLUMNS": "200"},
    )
    assert audit.exit_code == 0 and "SEO audit" in audit.output and "Conversion audit" in audit.output
    analyse = runner.invoke(cli, ["analyse", str(sample_csv), "--report"], env={"COLUMNS": "200"})
    assert analyse.exit_code == 0 and "Report:" in analyse.output


def test_cli_approvals_cycle() -> None:
    queued = runner.invoke(cli, ["invoke", "notify_team", "-a", "message=Report ready"])
    action_id = json.loads(queued.output)["action_id"]
    assert action_id in runner.invoke(cli, ["approvals"], env={"COLUMNS": "200"}).output
    assert runner.invoke(cli, ["approve", action_id]).exit_code == 0
    assert "Nothing awaiting" in runner.invoke(cli, ["approvals"]).output
    assert runner.invoke(cli, ["reject", action_id]).exit_code == 1


def test_cli_doctor_and_init(tmp_path: Path) -> None:
    doctor = runner.invoke(cli, ["doctor"], env={"COLUMNS": "200"})
    assert doctor.exit_code == 0 and "All checks passed" in doctor.output
    bad = runner.invoke(cli, ["doctor"], env={"AMPLORA_PROVIDER": "openai", "COLUMNS": "200"})
    assert bad.exit_code == 1
    target = tmp_path / "proj"
    assert runner.invoke(cli, ["init", str(target)]).exit_code == 0
    assert "AMPLORA_PROVIDER=mock" in (target / ".env").read_text()
    assert "Kestrel Data School" in (target / "brand.yaml").read_text()
    assert "skip" in runner.invoke(cli, ["init", str(target)]).output


def test_cli_rejects_unknown_provider() -> None:
    assert runner.invoke(cli, ["run", "hello there", "-p", "nope"]).exit_code != 0


# ----------------------------------------------------------------------------- configuration
def test_settings_parse_csv_and_json_lists(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AMPLORA_FALLBACK_PROVIDERS", "openai, anthropic")
    monkeypatch.setenv("AMPLORA_CORS_ORIGINS", '["http://a", "http://b"]')
    monkeypatch.setenv("AMPLORA_TEMPERATURE", "")
    s = Settings()
    assert s.provider_chain() == ["mock", "openai", "anthropic"]
    assert s.cors_origins == ["http://a", "http://b"]
    assert s.temperature is None


def test_settings_reject_unknown_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AMPLORA_PROVIDER", "skynet")
    with pytest.raises(ValueError):
        Settings()


# ----------------------------------------------------------------------------- README hygiene
def test_readme_has_no_hyphens_dashes_or_emoji() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    forbidden = re.findall(r"[\-\u2010\u2011\u2012\u2013\u2014\u2015\u2212]", text)
    assert not forbidden, f"README contains {len(forbidden)} hyphen or dash characters"
    emoji = re.findall(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]", text)
    assert not emoji, f"README contains emoji: {emoji[:5]}"


def test_readme_images_exist() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    images = re.findall(r'src="(docs/assets/[^"]+)"', text) + re.findall(r"\]\((docs/assets/[^)]+)\)", text)
    assert len(images) >= 10
    for image in images:
        assert (ROOT / image).exists(), image
