from __future__ import annotations

import pytest

from app.artifacts.store import ArtifactStore
from app.providers.model3d.base import Mock3DProvider, get_3d_provider


@pytest.mark.asyncio
async def test_mock3d_returns_labeled_mock(tmp_path, monkeypatch):
    monkeypatch.setenv("XYLE_DATA_DIR", str(tmp_path / "data"))
    from app import config

    config.settings = config.Settings()
    provider = Mock3DProvider()
    result = await provider.text_to_3d("a red cube")
    assert result["ok"] is True
    assert result["mock"] is True
    assert "MOCK MODE" in result["message"]


@pytest.mark.asyncio
async def test_unconfigured_hunyuan_without_mock_returns_error():
    provider, used_mock = get_3d_provider("hunyuan3d", allow_mock_fallback=False)
    assert used_mock is False
    result = await provider.text_to_3d("robot")
    assert result["ok"] is False
    assert "not configured" in result["error"].lower()


@pytest.mark.asyncio
async def test_save_model_3d_artifact(tmp_path, monkeypatch):
    monkeypatch.setenv("XYLE_DATA_DIR", str(tmp_path / "data"))
    from app import config

    config.settings = config.Settings()
    from app.db.models import init_db

    init_db()
    store = ArtifactStore()
    provider = Mock3DProvider()
    gen = await provider.text_to_3d("crate")
    artifact = store.save_model_3d(
        source_path=gen["path"],
        source_prompt="crate",
        provider="mock3d",
        output_format="glb",
        metadata=gen.get("metadata"),
        mock=True,
    )
    assert artifact["type"] == "model_3d"
    assert artifact["download_url"].startswith("/api/artifacts/")
    path = store.resolve_file_path(artifact["id"])
    assert path.exists()


def test_resolve_file_blocks_escape(tmp_path, monkeypatch):
    import uuid

    monkeypatch.setenv("XYLE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("XYLE_DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    from app import config

    config.settings = config.Settings()
    from app.db.models import ArtifactRecord, SessionLocal, init_db, rebind_engine

    rebind_engine(config.settings.database_url)
    init_db()
    store = ArtifactStore()
    outside = tmp_path / "outside.glb"
    outside.write_bytes(b"fake")
    aid = str(uuid.uuid4())
    with SessionLocal() as db:
        row = ArtifactRecord(id=aid, type="model_3d", path=str(outside), artifact_metadata={})
        db.add(row)
        db.commit()
    with pytest.raises(PermissionError):
        store.resolve_file_path(aid)
