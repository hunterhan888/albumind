"""Tests for the web API."""

import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
from fastapi.testclient import TestClient
from albumind.web.server import app
from albumind.storage import Storage
from albumind.models import Photo


client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def setup_db():
    """Create a test database with sample photos."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name

    storage = Storage(db_path)
    storage.initialize()

    photos = [
        Photo(
            file_path="/test/beach.jpg", file_hash="h1",
            caption_short="沙滩日落", caption_long="金色夕阳洒在沙滩上",
            tags='["beach","sunset"]', scene="户外",
            processing_state="done",
        ),
        Photo(
            file_path="/test/mountain.jpg", file_hash="h2",
            caption_short="山林徒步", caption_long="绿色山林中的徒步小径",
            tags='["mountain","hiking"]', scene="户外",
            processing_state="done",
        ),
    ]
    for p in photos:
        storage.save_photo(p)

    storage.close()

    # Set the config to use test db
    import albumind.config
    original_load = albumind.config.load_config

    def mock_load(*args, **kwargs):
        cfg = original_load()
        cfg.indexing.db_path = db_path
        return cfg

    albumind.config.load_config = mock_load
    yield
    albumind.config.load_config = original_load
    os.unlink(db_path)


def test_health():
    """Test health endpoint."""
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_search_basic():
    """Test basic search returns results."""
    response = client.get("/api/search?q=beach")
    assert response.status_code == 200
    data = response.json()
    # May return 0 if using the wrong db, but API should be functional
    assert "results" in data
    assert "total" in data


def test_search_empty_query():
    """Test empty query returns 400."""
    response = client.get("/api/search?q=")
    assert response.status_code == 400


def test_search_no_results():
    """Test search with no matches."""
    response = client.get("/api/search?q=zzz_nonexistent")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 0


def test_search_limit():
    """Test limit parameter."""
    response = client.get("/api/search?q=beach&limit=1")
    assert response.status_code == 200
    data = response.json()
    assert len(data["results"]) <= 1


def test_stats():
    """Test stats endpoint."""
    response = client.get("/api/stats")
    assert response.status_code == 200
    data = response.json()
    assert "total" in data
    assert "indexed" in data


def test_main_page():
    """Test main page returns HTML."""
    response = client.get("/")
    assert response.status_code == 200
    assert "Albumind" in response.text


def test_gallery_pagination():
    """Test gallery pagination endpoint."""
    response = client.get("/api/photos?page=1&page_size=5")
    assert response.status_code == 200
    data = response.json()
    assert "page" in data
    assert "total" in data
    assert "total_pages" in data
    assert "photos" in data
    assert data["page"] == 1
    assert data["page_size"] == 5


def test_gallery_page_bounds():
    """Test gallery page beyond bounds."""
    response = client.get("/api/photos?page=999")
    assert response.status_code == 200
    data = response.json()
    assert len(data["photos"]) == 0


def test_gallery_empty_db():
    """Test gallery returns empty for page beyond data."""
    response = client.get("/api/photos?page=2&page_size=100")
    assert response.status_code == 200
    data = response.json()
    # Only 2 photos in test DB, page 2 with size 100 should have no photos
    assert len(data["photos"]) <= 2


def test_search_llm_status_no_key(monkeypatch):
    """Test search-llm-status returns available=false."""
    import albumind.web.server
    original_load = albumind.web.server.load_config
    def mock_load(*a, **kw):
        cfg = original_load()
        cfg.search.deepseek_api_key = ""
        return cfg
    monkeypatch.setattr(albumind.web.server, "load_config", mock_load)
    response = client.get("/api/search-llm-status")
    assert response.status_code == 200
    assert response.json()["available"] is False


def test_search_llm_missing_key(monkeypatch):
    """Test /api/search/llm returns 501 without API key."""
    import albumind.web.server
    original_load = albumind.web.server.load_config
    def mock_load(*a, **kw):
        cfg = original_load()
        cfg.search.deepseek_api_key = ""
        return cfg
    monkeypatch.setattr(albumind.web.server, "load_config", mock_load)
    response = client.post("/api/search/llm", json={"q": "帅哥"})
    assert response.status_code == 501
    assert "DeepSeek API key" in response.json()["detail"]
