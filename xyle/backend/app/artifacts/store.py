from __future__ import annotations

import shutil
import uuid
from pathlib import Path
from typing import Any

from app.artifacts.schema import ArtifactType
from app.config import settings
from app.db.models import ArtifactRecord, SessionLocal
from app.providers.model3d.base import ALLOWED_3D_EXTENSIONS, MAX_3D_FILE_BYTES


class ArtifactStore:
    def __init__(self) -> None:
        self.root = settings.data_dir / "artifacts"
        self.models_dir = self.root / "models"
        self.root.mkdir(parents=True, exist_ok=True)
        self.models_dir.mkdir(parents=True, exist_ok=True)

    def _artifact_urls(self, artifact_id: str) -> dict[str, str]:
        base = f"/api/artifacts/{artifact_id}/file"
        return {"download_url": base, "preview_url": base}

    def resolve_file_path(self, artifact_id: str) -> Path:
        row = self.get(artifact_id)
        if not row:
            raise FileNotFoundError("Artifact not found")
        path = Path(row["path"]).resolve()
        root = self.root.resolve()
        if root not in path.parents and path != root:
            raise PermissionError("Artifact path escapes storage root")
        if not path.exists() or not path.is_file():
            raise FileNotFoundError("Artifact file missing")
        ext = path.suffix.lower()
        if ext not in ALLOWED_3D_EXTENSIONS and row.get("type") == "model_3d":
            raise PermissionError(f"Disallowed model extension: {ext}")
        if path.stat().st_size > MAX_3D_FILE_BYTES:
            raise PermissionError("Artifact file exceeds max size")
        return path

    def save_model_3d(
        self,
        *,
        source_path: str,
        source_prompt: str,
        provider: str,
        output_format: str = "glb",
        metadata: dict[str, Any] | None = None,
        source_trace_id: str | None = None,
        mock: bool = False,
    ) -> dict[str, Any]:
        src = Path(source_path)
        ext = f".{output_format.lstrip('.')}"
        if ext not in ALLOWED_3D_EXTENSIONS:
            raise ValueError(f"Unsupported 3D format: {output_format}")
        if not src.exists():
            raise FileNotFoundError(f"Source model not found: {source_path}")
        size = src.stat().st_size
        if size > MAX_3D_FILE_BYTES:
            raise ValueError("Model file exceeds max allowed size")

        aid = str(uuid.uuid4())
        dest = self.models_dir / f"{aid}{ext}"
        shutil.copy2(src, dest)

        meta = {
            **(metadata or {}),
            "format": output_format,
            "source_prompt": source_prompt,
            "provider": provider,
            "mock": mock,
            "name": metadata.get("name") if metadata else f"model-{aid[:8]}",
        }
        if not meta.get("name"):
            meta["name"] = f"model-{aid[:8]}"

        with SessionLocal() as db:
            row = ArtifactRecord(
                id=aid,
                type=ArtifactType.MODEL_3D.value,
                path=str(dest),
                source_trace_id=source_trace_id,
                artifact_metadata=meta,
            )
            db.add(row)
            db.commit()
            db.refresh(row)

        artifact = self.to_model3d_artifact(row.id)
        return artifact

    def to_model3d_artifact(self, artifact_id: str) -> dict[str, Any]:
        row = self.get(artifact_id)
        if not row:
            raise KeyError(artifact_id)
        meta = row.get("metadata") or {}
        urls = self._artifact_urls(artifact_id)
        return {
            "id": row["id"],
            "type": "model_3d",
            "format": meta.get("format", "glb"),
            "path": row["path"],
            **urls,
            "source_prompt": meta.get("source_prompt", ""),
            "provider": meta.get("provider", ""),
            "metadata": {
                "vertices": meta.get("vertices"),
                "faces": meta.get("faces"),
                "textures": meta.get("textures", []),
                "generation_options": meta.get("generation_options", {}),
                "mock": meta.get("mock", False),
                "name": meta.get("name"),
            },
            "created_at": row["created_at"],
        }

    def save_image(
        self,
        *,
        source_path: str,
        source_prompt: str,
        provider: str,
        metadata: dict[str, Any] | None = None,
        mock: bool = False,
    ) -> dict[str, Any]:
        src = Path(source_path)
        ext = src.suffix.lower() or ".png"
        aid = str(uuid.uuid4())
        dest_dir = self.root / "image"
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"{aid}{ext}"
        if not src.exists():
            raise FileNotFoundError(f"Source image not found: {source_path}")
        shutil.copy2(src, dest)
        meta = {
            **(metadata or {}),
            "source_prompt": source_prompt,
            "provider": provider,
            "mock": mock,
            "format": ext.lstrip("."),
        }
        with SessionLocal() as db:
            row = ArtifactRecord(
                id=aid,
                type=ArtifactType.IMAGE.value,
                path=str(dest),
                artifact_metadata=meta,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
        return self.to_image_artifact(aid)

    def to_image_artifact(self, artifact_id: str) -> dict[str, Any]:
        row = self.get(artifact_id)
        if not row:
            raise KeyError(artifact_id)
        meta = row.get("metadata") or {}
        urls = self._artifact_urls(artifact_id)
        return {
            "id": row["id"],
            "type": "image",
            "format": meta.get("format", "png"),
            "path": row["path"],
            **urls,
            "source_prompt": meta.get("source_prompt", meta.get("prompt", "")),
            "provider": meta.get("provider", ""),
            "metadata": {
                "width": meta.get("width"),
                "height": meta.get("height"),
                "mock": meta.get("mock", False),
                "prompt": meta.get("prompt", meta.get("source_prompt", "")),
            },
            "created_at": row["created_at"],
        }

    def save(
        self,
        *,
        artifact_type: str | ArtifactType,
        path: str | None = None,
        content: bytes | str | None = None,
        source_task_id: str | None = None,
        source_trace_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        aid = str(uuid.uuid4())
        atype = artifact_type.value if isinstance(artifact_type, ArtifactType) else artifact_type
        dest_dir = self.root / atype if atype != "model_3d" else self.models_dir
        dest_dir.mkdir(parents=True, exist_ok=True)

        if content is not None:
            ext = metadata.get("extension", ".txt") if metadata else ".txt"
            dest = dest_dir / f"{aid}{ext}"
            if isinstance(content, bytes):
                dest.write_bytes(content)
            else:
                dest.write_text(content, encoding="utf-8")
            stored_path = str(dest)
        elif path:
            src = Path(path)
            ext = src.suffix or ".bin"
            dest = dest_dir / f"{aid}{ext}"
            if src.exists():
                if src.stat().st_size > MAX_3D_FILE_BYTES:
                    raise ValueError("File exceeds max artifact size")
                shutil.copy2(src, dest)
            stored_path = str(dest)
        else:
            stored_path = ""

        with SessionLocal() as db:
            row = ArtifactRecord(
                id=aid,
                type=atype,
                path=stored_path,
                source_task_id=source_task_id,
                source_trace_id=source_trace_id,
                artifact_metadata=metadata or {},
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            result = {
                "id": row.id,
                "type": row.type,
                "path": row.path,
                "source_task_id": row.source_task_id,
                "source_trace_id": row.source_trace_id,
                "metadata": row.artifact_metadata,
                "created_at": row.created_at.isoformat(),
            }
            if atype == "model_3d":
                return self.to_model3d_artifact(row.id)
            return result

    def list(self, limit: int = 50, artifact_type: str | None = None) -> list[dict]:
        with SessionLocal() as db:
            q = db.query(ArtifactRecord).order_by(ArtifactRecord.created_at.desc())
            if artifact_type:
                q = q.filter(ArtifactRecord.type == artifact_type)
            rows = q.limit(limit).all()
            return [
                {
                    "id": r.id,
                    "type": r.type,
                    "path": r.path,
                    "source_task_id": r.source_task_id,
                    "source_trace_id": r.source_trace_id,
                    "metadata": r.artifact_metadata,
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ]

    def get(self, artifact_id: str) -> dict | None:
        with SessionLocal() as db:
            row = db.get(ArtifactRecord, artifact_id)
            if not row:
                return None
            return {
                "id": row.id,
                "type": row.type,
                "path": row.path,
                "source_task_id": row.source_task_id,
                "source_trace_id": row.source_trace_id,
                "metadata": row.artifact_metadata,
                "created_at": row.created_at.isoformat(),
            }
