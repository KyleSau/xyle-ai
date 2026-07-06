from __future__ import annotations

from app.news.jobs import _tokenize
from app.news.sources.rss import _extract_image
from app.news.sources.reddit import _reddit_image
from app.news.sources.youtube import normalize_category


def test_extract_image_media_content():
    entry = {"media_content": [{"url": "https://img.example/a.jpg"}]}
    assert _extract_image(entry) == "https://img.example/a.jpg"


def test_extract_image_prefers_widest():
    entry = {
        "media_content": [
            {"url": "https://img.example/small.jpg", "width": "240"},
            {"url": "https://img.example/large.jpg", "width": "976"},
            {"url": "https://img.example/medium.jpg", "width": "480"},
        ]
    }
    assert _extract_image(entry) == "https://img.example/large.jpg"


def test_extract_image_upgrades_bbc_thumbnail():
    entry = {
        "media_thumbnail": [
            {"url": "https://ichef.bbci.co.uk/news/240/cpsprodpb/abc/ship.jpg"}
        ]
    }
    assert _extract_image(entry) == "https://ichef.bbci.co.uk/news/800/cpsprodpb/abc/ship.jpg"


def test_extract_image_upgrades_npr_thumbnail():
    entry = {"media_content": [{"url": "https://media.npr.org/assets/img/x-s400-c85.jpg"}]}
    assert _extract_image(entry) == "https://media.npr.org/assets/img/x-s800-c85.jpg"


def test_extract_image_upgrades_width_query():
    entry = {"media_content": [{"url": "https://img.example/a.jpg?width=200"}]}
    assert _extract_image(entry) == "https://img.example/a.jpg?width=800"


def test_extract_image_enclosure():
    entry = {"enclosures": [{"href": "https://img.example/b.png", "type": "image/png"}]}
    assert _extract_image(entry) == "https://img.example/b.png"


def test_extract_image_from_summary_img():
    entry = {"summary": "<p>Hi</p><img src='https://img.example/c.webp'/>"}
    assert _extract_image(entry) == "https://img.example/c.webp"


def test_extract_image_none():
    assert _extract_image({"summary": "no image here"}) is None


def test_reddit_preview_image():
    data = {"preview": {"images": [{"source": {"url": "https://i.redd.it/x.jpg?width=1"}}]}}
    assert _reddit_image(data) == "https://i.redd.it/x.jpg?width=1"


def test_reddit_direct_image_url():
    data = {"url_overridden_by_dest": "https://i.redd.it/y.png"}
    assert _reddit_image(data) == "https://i.redd.it/y.png"


def test_reddit_no_image():
    assert _reddit_image({"thumbnail": "self"}) is None


def test_youtube_category_normalize():
    assert normalize_category("world_news") == "world"
    assert normalize_category("tech") == "technology"
    assert normalize_category("ai") == "ai"


def test_tokenize_matching():
    a = _tokenize("Federal Reserve raises interest rates")
    b = _tokenize("Fed rates decision: interest rates higher")
    assert len(a & b) >= 2
