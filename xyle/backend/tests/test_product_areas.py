from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.news.router import router as news_router
from app.video.router import router as video_router
from app.video.store import extract_video_id


@pytest.fixture
def product_client(tmp_path, monkeypatch):
    monkeypatch.setenv("XYLE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("XYLE_DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    from app import config
    from app.db.models import init_db, rebind_engine

    config.settings = config.Settings()
    rebind_engine(config.settings.database_url)
    init_db()
    app = FastAPI()
    app.include_router(news_router)
    app.include_router(video_router)
    return TestClient(app)


def test_extract_video_id():
    assert extract_video_id("dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_video_id("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"


def test_news_latest_empty(product_client):
    res = product_client.get("/api/news/latest")
    assert res.status_code == 200
    assert res.json()["ok"] is True


def test_video_feed_empty(product_client):
    res = product_client.get("/api/video/feed")
    assert res.status_code == 200
    assert res.json()["items"] == []


def test_video_analyze_invalid(product_client):
    res = product_client.post("/api/video/analyze", json={"url": "not-a-url"})
    assert res.status_code == 400
