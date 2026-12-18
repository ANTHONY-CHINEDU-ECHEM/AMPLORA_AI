"""Persistence gateway. All database access goes through :class:`Repository`.

Methods return plain dictionaries rather than ORM instances, so callers never touch a
detached session and API serialisation is trivial.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from amplora.exceptions import NotFoundError
from amplora.storage.models import (
    ActionRecord,
    ArtifactRecord,
    Base,
    CampaignRecord,
    MemoryRecord,
    RunRecord,
    ScheduledPostRecord,
    utcnow,
)


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def to_dict(obj: Any) -> dict[str, Any]:
    data: dict[str, Any] = {}
    for attr in inspect(obj).mapper.column_attrs:
        value = getattr(obj, attr.key)
        if isinstance(value, datetime):
            value = _as_utc(value).isoformat()  # type: ignore[union-attr]
        data[attr.key] = value
    return data


class Repository:
    def __init__(self, url: str) -> None:
        if url.startswith("sqlite:///") and ":memory:" not in url:
            Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        self.engine: Engine = create_engine(url, connect_args=connect_args, future=True)
        self._sessions = sessionmaker(self.engine, expire_on_commit=False)
        Base.metadata.create_all(self.engine)

    def close(self) -> None:
        """Release pooled connections."""
        self.engine.dispose()

    @contextmanager
    def session(self) -> Iterator[Session]:
        session = self._sessions()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # ------------------------------------------------------------------ runs
    def create_run(self, goal: str, *, provider: str, session_id: str | None = None) -> str:
        with self.session() as s:
            record = RunRecord(goal=goal, provider=provider, session_id=session_id)
            s.add(record)
            s.flush()
            return record.id

    def finish_run(
        self,
        run_id: str,
        *,
        status: str,
        final_answer: str,
        steps: list[dict[str, Any]],
        usage: dict[str, Any],
        error: str | None = None,
    ) -> None:
        with self.session() as s:
            record = s.get(RunRecord, run_id)
            if record is None:
                raise NotFoundError(f"run {run_id} not found")
            record.status = status
            record.final_answer = final_answer
            record.steps = steps
            record.usage = usage
            record.error = error
            record.finished_at = utcnow()

    def get_run(self, run_id: str) -> dict[str, Any]:
        with self.session() as s:
            record = s.get(RunRecord, run_id)
            if record is None:
                raise NotFoundError(f"run {run_id} not found")
            return to_dict(record)

    def list_runs(self, limit: int = 50, session_id: str | None = None) -> list[dict[str, Any]]:
        with self.session() as s:
            stmt = select(RunRecord).order_by(RunRecord.created_at.desc()).limit(limit)
            if session_id:
                stmt = stmt.where(RunRecord.session_id == session_id)
            return [to_dict(r) for r in s.scalars(stmt)]

    def session_history(self, session_id: str, limit: int = 6) -> list[dict[str, Any]]:
        runs = self.list_runs(limit=limit, session_id=session_id)
        return list(reversed(runs))

    # ------------------------------------------------------------------ artifacts
    def save_artifact(
        self,
        *,
        kind: str,
        title: str,
        content: dict[str, Any],
        run_id: str | None = None,
        campaign_id: str | None = None,
    ) -> str:
        with self.session() as s:
            record = ArtifactRecord(
                kind=kind,
                title=title[:300],
                content=content,
                run_id=run_id,
                campaign_id=campaign_id,
            )
            s.add(record)
            s.flush()
            return record.id

    def get_artifact(self, artifact_id: str) -> dict[str, Any]:
        with self.session() as s:
            record = s.get(ArtifactRecord, artifact_id)
            if record is None:
                raise NotFoundError(f"artifact {artifact_id} not found")
            return to_dict(record)

    def list_artifacts(
        self, *, kind: str | None = None, campaign_id: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        with self.session() as s:
            stmt = select(ArtifactRecord).order_by(ArtifactRecord.created_at.desc()).limit(limit)
            if kind:
                stmt = stmt.where(ArtifactRecord.kind == kind)
            if campaign_id:
                stmt = stmt.where(ArtifactRecord.campaign_id == campaign_id)
            return [to_dict(r) for r in s.scalars(stmt)]

    # ------------------------------------------------------------------ campaigns
    def save_campaign(
        self,
        *,
        name: str,
        objective: str,
        budget: float,
        plan: dict[str, Any],
        status: str = "draft",
    ) -> str:
        with self.session() as s:
            record = CampaignRecord(name=name, objective=objective, budget=budget, plan=plan, status=status)
            s.add(record)
            s.flush()
            return record.id

    def get_campaign(self, campaign_id: str) -> dict[str, Any]:
        with self.session() as s:
            record = s.get(CampaignRecord, campaign_id)
            if record is None:
                raise NotFoundError(f"campaign {campaign_id} not found")
            return to_dict(record)

    def list_campaigns(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.session() as s:
            stmt = select(CampaignRecord).order_by(CampaignRecord.created_at.desc()).limit(limit)
            return [to_dict(r) for r in s.scalars(stmt)]

    def update_campaign_status(self, campaign_id: str, status: str) -> None:
        with self.session() as s:
            record = s.get(CampaignRecord, campaign_id)
            if record is None:
                raise NotFoundError(f"campaign {campaign_id} not found")
            record.status = status

    # ------------------------------------------------------------------ actions
    def create_action(self, *, tool: str, arguments: dict[str, Any], summary: str, run_id: str | None) -> str:
        with self.session() as s:
            record = ActionRecord(tool=tool, arguments=arguments, summary=summary, run_id=run_id)
            s.add(record)
            s.flush()
            return record.id

    def get_action(self, action_id: str) -> dict[str, Any]:
        with self.session() as s:
            record = s.get(ActionRecord, action_id)
            if record is None:
                raise NotFoundError(f"action {action_id} not found")
            return to_dict(record)

    def list_actions(self, status: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        with self.session() as s:
            stmt = select(ActionRecord).order_by(ActionRecord.created_at.desc()).limit(limit)
            if status:
                stmt = stmt.where(ActionRecord.status == status)
            return [to_dict(r) for r in s.scalars(stmt)]

    def decide_action(self, action_id: str, *, status: str, result: dict[str, Any] | None = None) -> dict[str, Any]:
        with self.session() as s:
            record = s.get(ActionRecord, action_id)
            if record is None:
                raise NotFoundError(f"action {action_id} not found")
            record.status = status
            record.result = result
            record.decided_at = utcnow()
            s.flush()
            return to_dict(record)

    # ------------------------------------------------------------------ schedule
    def schedule_post(
        self,
        *,
        channel: str,
        content: str,
        scheduled_for: datetime,
        campaign_id: str | None = None,
    ) -> str:
        with self.session() as s:
            record = ScheduledPostRecord(
                channel=channel,
                content=content,
                scheduled_for=_as_utc(scheduled_for),
                campaign_id=campaign_id,
            )
            s.add(record)
            s.flush()
            return record.id

    def list_scheduled(self, *, status: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        with self.session() as s:
            stmt = select(ScheduledPostRecord).order_by(ScheduledPostRecord.scheduled_for.asc()).limit(limit)
            if status:
                stmt = stmt.where(ScheduledPostRecord.status == status)
            return [to_dict(r) for r in s.scalars(stmt)]

    def due_posts(self, now: datetime | None = None) -> list[dict[str, Any]]:
        now = now or utcnow()
        return [
            p
            for p in self.list_scheduled(status="scheduled", limit=1000)
            if datetime.fromisoformat(p["scheduled_for"]) <= now
        ]

    def mark_post(self, post_id: str, *, status: str, receipt: dict[str, Any] | None = None) -> None:
        with self.session() as s:
            record = s.get(ScheduledPostRecord, post_id)
            if record is None:
                raise NotFoundError(f"scheduled post {post_id} not found")
            record.status = status
            record.attempts += 1
            record.receipt = receipt

    # ------------------------------------------------------------------ memory
    def add_memory(self, text: str, *, namespace: str = "default", tags: list[str] | None = None) -> str:
        with self.session() as s:
            record = MemoryRecord(text=text, namespace=namespace, tags=tags or [])
            s.add(record)
            s.flush()
            return record.id

    def list_memories(self, namespace: str = "default", limit: int = 500) -> list[dict[str, Any]]:
        with self.session() as s:
            stmt = (
                select(MemoryRecord)
                .where(MemoryRecord.namespace == namespace)
                .order_by(MemoryRecord.created_at.desc())
                .limit(limit)
            )
            return [to_dict(r) for r in s.scalars(stmt)]

    # ------------------------------------------------------------------ stats
    def stats(self) -> dict[str, int]:
        with self.session() as s:

            def count(model: Any, *where: Any) -> int:
                stmt = select(func.count()).select_from(model)
                for clause in where:
                    stmt = stmt.where(clause)
                return int(s.scalar(stmt) or 0)

            return {
                "runs": count(RunRecord),
                "artifacts": count(ArtifactRecord),
                "campaigns": count(CampaignRecord),
                "pending_actions": count(ActionRecord, ActionRecord.status == "pending"),
                "scheduled_posts": count(ScheduledPostRecord, ScheduledPostRecord.status == "scheduled"),
            }
