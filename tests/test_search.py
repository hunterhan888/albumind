"""Tests for the search engine."""

import os
import sys
import tempfile

# Ensure src is on path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
from albumind.search import SearchEngine, SearchResults
from albumind.models import Photo
from albumind.storage import Storage


@pytest.fixture
def db_path():
    """Create a temporary database with test photos."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        path = f.name

    storage = Storage(path)
    storage.initialize()

    photos = [
        Photo(
            file_path="/test/beach_sunset.jpg",
            file_hash="h1",
            caption_short="Sunset at the beach",
            caption_long="Beautiful sunset view at the sandy beach",
            tags='["beach","sunset","golden"]',
            scene="outdoor",
            main_subjects='["sun","ocean"]',
        ),
        Photo(
            file_path="/test/mountain_hike.jpg",
            file_hash="h2",
            caption_short="Hiking in mountains",
            caption_long="Green mountain trail with wildflowers",
            tags='["mountain","hiking","nature"]',
            scene="outdoor",
            main_subjects='["trees","trail"]',
        ),
        Photo(
            file_path="/test/office_desk.jpg",
            file_hash="h3",
            caption_short="Cluttered office desk",
            caption_long="Messy desk with computer and papers",
            tags='["office","desk","work"]',
            scene="indoor",
            main_subjects='["computer","papers"]',
        ),
    ]
    for p in photos:
        storage.save_photo(p)

    storage.close()
    yield path

    # Cleanup
    os.unlink(path)


def test_search_basic(db_path):
    """Test basic FTS5 text search returns matching results."""
    engine = SearchEngine(db_path)
    results = engine.search("beach")
    assert len(results.results) > 0
    assert results.search_type == "text"
    assert all("beach" in r.tags for r in results.results)
    engine.close()


def test_search_no_results(db_path):
    """Test search with no matching query."""
    engine = SearchEngine(db_path)
    results = engine.search("zzz_nonexistent_xyz")
    assert len(results.results) == 0
    assert results.total_count == 0
    engine.close()


def test_search_multiple_keywords(db_path):
    """Test AND logic with multiple keywords."""
    engine = SearchEngine(db_path)
    results = engine.search("beach sunset")
    assert len(results.results) > 0
    engine.close()


def test_search_scene_filter(db_path):
    """Test searching by scene classification."""
    engine = SearchEngine(db_path)
    results = engine.search("indoor")
    assert len(results.results) > 0
    assert all(r.scene == "indoor" for r in results.results)
    engine.close()


def test_search_limit(db_path):
    """Test result limiting."""
    engine = SearchEngine(db_path)
    results = engine.search("outdoor", limit=1)
    assert len(results.results) <= 1
    engine.close()


def test_search_empty_query(db_path):
    """Test empty query handling."""
    engine = SearchEngine(db_path)
    results = engine.search("")
    assert len(results.results) == 0
    engine.close()


def test_search_sanitize_special_chars(db_path):
    """Test that special characters are stripped."""
    engine = SearchEngine(db_path)
    # Special chars should be stripped, "beach" should still match
    results = engine.search("beach!!! @#$%")
    assert len(results.results) > 0
    engine.close()


def test_search_long_query_truncation(db_path):
    """Test that long queries are truncated."""
    engine = SearchEngine(db_path)
    long_query = "beach " * 100
    results = engine.search(long_query)
    # Should not crash, should at least try to search
    assert results is not None
    engine.close()


def test_search_threshold_logic(db_path):
    """Test that threshold controls vector search triggering."""
    engine = SearchEngine(db_path)
    # With high threshold (100), vector search would trigger
    # But CLIP isn't available, so it stays text-only
    results = engine.search("beach", threshold=100)
    assert results.search_type == "text"
    engine.close()


def test_open_photo_nonexistent(db_path):
    """Test opening a non-existent photo returns False."""
    engine = SearchEngine(db_path)
    result = engine.open_photo("/nonexistent/path.jpg")
    assert result is False
    engine.close()


def test_deepseek_search_empty_db(tmp_path):
    """Test deepseek_search returns empty list on empty database."""
    engine = SearchEngine(str(tmp_path / "empty.db"))
    results = engine.deepseek_search("帅哥")
    assert results == []
    engine.close()


def test_deepseek_search_api_failure(db_path, monkeypatch):
    """Test deepseek_search handles API failure gracefully."""
    import httpx
    class MockClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def post(self, *a, **kw):
            raise httpx.RequestError("mock failure")

    monkeypatch.setattr(httpx, "Client", MockClient)
    engine = SearchEngine(db_path)
    results = engine.deepseek_search("帅哥")
    assert results == []
    engine.close()


def test_deepseek_search_performance(db_path, monkeypatch):
    """SC3: deepseek_search with 200 mock photos should complete in <10s."""
    import httpx
    import json

    # Insert ~200 mock photos
    from albumind.models import Photo
    for i in range(200):
        p = Photo(
            file_path=f"/test/photo_{i}.jpg",
            file_hash=f"h{i:04d}",
            caption_short=f"照片{i}的简短描述",
            caption_long=f"照片{i}的详细描述",
            tags=json.dumps(["tag"]),
            scene="户外",
            processing_state="done",
        )
        engine_prep = SearchEngine(db_path)
        engine_prep.storage.save_photo(p)
        engine_prep.close()

    # Mock DeepSeek to return instantly
    mock_response = {
        "choices": [{
            "message": {
                "content": json.dumps([
                    {"photo_id": i, "relevance_score": 0.5,
                     "explanation": "测试"}
                    for i in range(1, 11)
                ])
            }
        }]
    }

    response_body = json.dumps(mock_response).encode()

    class FastMockResponse:
        status_code = 200
        def json(self): return mock_response
        @property
        def text(self): return response_body.decode()

    class FastMockClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def post(self, *a, **kw): return FastMockResponse()

    monkeypatch.setattr(httpx, "Client", FastMockClient)

    import time
    engine = SearchEngine(db_path)
    start = time.time()
    results = engine.deepseek_search("测试")
    elapsed = time.time() - start
    assert len(results) > 0
    assert elapsed < 10.0, f"Performance test failed: {elapsed:.2f}s > 10s"
    engine.close()
