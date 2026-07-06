from __future__ import annotations

from enum import Enum
from typing import Any


class ArtifactType(str, Enum):
    CODE_PATCH = "code_patch"
    GENERATED_FILE = "generated_file"
    IMAGE = "image"
    VIDEO = "video"
    REPORT = "report"
    TASK_GRAPH = "task_graph"
    EVAL_RESULT = "eval_result"
    TRACE_EXPORT = "trace_export"
    MODEL_3D = "model_3d"


def artifact_to_dict(artifact) -> dict[str, Any]:
    return {
        "id": artifact.id,
        "type": artifact.type,
        "path": artifact.path,
        "source_task_id": artifact.source_task_id,
        "source_trace_id": artifact.source_trace_id,
        "metadata": artifact.metadata or {},
        "created_at": artifact.created_at.isoformat() if artifact.created_at else "",
    }
