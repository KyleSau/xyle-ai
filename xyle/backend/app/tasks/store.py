from __future__ import annotations

import uuid
from typing import Any

from app.db.models import SessionLocal, TaskCheckpointRecord, TaskGraphRecord, TaskVerificationRecord
from app.tasks.schema import TaskCheckpoint, TaskGraph, TaskVerificationResult


class TaskStore:
    def save_graph(self, graph: TaskGraph) -> str:
        with SessionLocal() as db:
            row = db.get(TaskGraphRecord, graph.id)
            payload = graph.to_dict()
            if row:
                row.restated_goal = graph.restated_goal
                row.tasks_json = payload["tasks"]
                row.status = graph.status
                row.active_task_id = graph.active_task_id
            else:
                row = TaskGraphRecord(
                    id=graph.id,
                    conversation_id=graph.conversation_id,
                    trace_id=graph.trace_id,
                    parent_goal=graph.parent_goal,
                    restated_goal=graph.restated_goal,
                    tasks_json=payload["tasks"],
                    status=graph.status,
                    active_task_id=graph.active_task_id,
                )
                db.add(row)
            db.commit()
        return graph.id

    def load_graph(self, graph_id: str) -> TaskGraph | None:
        with SessionLocal() as db:
            row = db.get(TaskGraphRecord, graph_id)
            if not row:
                return None
            return TaskGraph.from_dict(
                {
                    "id": row.id,
                    "parent_goal": row.parent_goal,
                    "restated_goal": row.restated_goal,
                    "tasks": row.tasks_json,
                    "status": row.status,
                    "active_task_id": row.active_task_id,
                    "conversation_id": row.conversation_id,
                    "trace_id": row.trace_id,
                }
            )

    def list_graphs(self, limit: int = 50, conversation_id: str | None = None) -> list[TaskGraph]:
        with SessionLocal() as db:
            q = db.query(TaskGraphRecord).order_by(TaskGraphRecord.created_at.desc())
            if conversation_id:
                q = q.filter(TaskGraphRecord.conversation_id == conversation_id)
            rows = q.limit(limit).all()
            return [
                TaskGraph.from_dict(
                    {
                        "id": r.id,
                        "parent_goal": r.parent_goal,
                        "restated_goal": r.restated_goal,
                        "tasks": r.tasks_json,
                        "status": r.status,
                        "active_task_id": r.active_task_id,
                        "conversation_id": r.conversation_id,
                        "trace_id": r.trace_id,
                    }
                )
                for r in rows
            ]

    def save_checkpoint(self, graph_id: str, checkpoint: TaskCheckpoint) -> str:
        cid = str(uuid.uuid4())
        with SessionLocal() as db:
            db.add(
                TaskCheckpointRecord(
                    id=cid,
                    graph_id=graph_id,
                    task_id=checkpoint.task_id,
                    payload=checkpoint.to_dict(),
                )
            )
            db.commit()
        return cid

    def save_verification(self, graph_id: str, result: TaskVerificationResult) -> str:
        vid = str(uuid.uuid4())
        with SessionLocal() as db:
            db.add(
                TaskVerificationRecord(
                    id=vid,
                    graph_id=graph_id,
                    task_id=result.task_id,
                    payload=result.to_dict(),
                )
            )
            db.commit()
        return vid

    def get_checkpoints(self, graph_id: str) -> list[dict[str, Any]]:
        with SessionLocal() as db:
            rows = (
                db.query(TaskCheckpointRecord)
                .filter(TaskCheckpointRecord.graph_id == graph_id)
                .order_by(TaskCheckpointRecord.created_at.asc())
                .all()
            )
            return [r.payload for r in rows]

    def get_verifications(self, graph_id: str) -> list[dict[str, Any]]:
        with SessionLocal() as db:
            rows = (
                db.query(TaskVerificationRecord)
                .filter(TaskVerificationRecord.graph_id == graph_id)
                .order_by(TaskVerificationRecord.created_at.asc())
                .all()
            )
            return [r.payload for r in rows]
