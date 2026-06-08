"""Search engine for natural language photo search.

Provides two-stage search: Level 1 (FTS5 text matching) → Level 2
(CLIP vector similarity). Falls back gracefully if CLIP is unavailable.
"""

import json
import logging
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from albumind.storage import Storage

logger = logging.getLogger(__name__)

# Maximum query length
MAX_QUERY_LENGTH = 200

# Default threshold: if text results >= this, skip vector search
DEFAULT_THRESHOLD = 3

# Default max results
DEFAULT_LIMIT = 50

# Score normalization constants
TEXT_SCORE_WEIGHT = 1.0
VECTOR_SCORE_WEIGHT = 1.0


@dataclass
class SearchResult:
    """A single matching photo with relevance information."""

    rank: int
    photo_id: int
    file_path: str
    file_name: str
    caption_short: str
    caption_long: str
    scene: str
    tags: list[str]
    main_subjects: list[str]
    score: float  # 0.0 - 1.0 (display as 0-100%)
    matched_fields: list[str]
    search_type: str  # "text", "vector", "hybrid"


@dataclass
class DeepSeekSearchResult:
    """A single photo matched by DeepSeek semantic search."""

    photo_id: int
    file_path: str
    file_name: str
    caption_short: str
    relevance_score: float = 0.0
    explanation: str = ""


@dataclass
class SearchResults:
    """Collection of search results returned to the CLI."""

    query: str
    results: list[SearchResult] = field(default_factory=list)
    total_count: int = 0
    search_type: str = "text"
    duration_ms: float = 0.0
    llm_fallback_used: bool = False
    clip_available: bool = False


class SearchEngine:
    """Search engine for natural language photo search.

    Provides a two-stage search: FTS5 text matching → optional CLIP
    vector similarity. Falls back gracefully if CLIP is unavailable.
    """

    def __init__(self, db_path: str):
        self.db_path = db_path
        self.storage = Storage(db_path)
        self.storage.initialize()
        self._clip_available: Optional[bool] = None


    @property
    def clip_available(self) -> bool:
        """Check if CLIP model is available for vector search."""
        if self._clip_available is None:
            try:
                from albumind.embedding import generate_embedding
                # Quick check by trying to load the model
                import open_clip  # noqa: F401
                import torch  # noqa: F401
                self._clip_available = True
            except Exception:
                self._clip_available = False
                logger.warning(
                    "CLIP not available. Vector search disabled. "
                    "Text search still works."
                )
        return self._clip_available

    def _sanitize_query(self, query: str) -> str:
        """Sanitize and normalize a search query.

        - Strip whitespace
        - Truncate to MAX_QUERY_LENGTH
        - Remove special characters (keep alphanumeric, spaces, Chinese chars)
        """
        query = query.strip()
        if len(query) > MAX_QUERY_LENGTH:
            logger.warning(
                "Query truncated from %d to %d characters",
                len(query), MAX_QUERY_LENGTH,
            )
            query = query[:MAX_QUERY_LENGTH]

        # Remove special characters but keep letters, digits, CJK, spaces
        query = re.sub(r'[^\w\s\u4e00-\u9fff]', ' ', query)
        query = re.sub(r'\s+', ' ', query).strip()

        return query

    @staticmethod
    def _has_cjk(text: str) -> bool:
        """Check if text contains any CJK characters."""
        for c in text:
            cp = ord(c)
            if (0x2E80 <= cp <= 0x2EFF or 0x3000 <= cp <= 0x303F or
                0x3040 <= cp <= 0x309F or 0x30A0 <= cp <= 0x30FF or
                0x3400 <= cp <= 0x4DBF or 0x4E00 <= cp <= 0x9FFF or
                0xF900 <= cp <= 0xFAFF or 0xFF00 <= cp <= 0xFFEF or
                0x20000 <= cp <= 0x2FFFF):
                return True
        return False

    def _fts_search(
        self, query: str, limit: int = DEFAULT_LIMIT
    ) -> list[dict[str, Any]]:
        """Search photos using FTS5 (for English) or LIKE (for CJK).

        SQLite FTS5 unicode61 tokenizer has unreliable CJK support
        on some versions. For CJK-heavy queries, we use LIKE with AND
        logic across caption, tags, scene, and subjects fields.
        For English/Latin queries, FTS5 with BM25 ranking is used.
        """
        if not self.storage.conn:
            raise RuntimeError("Database not initialized")

        terms = [t for t in query.split() if t]
        if not terms:
            return []

        has_cjk = any(self._has_cjk(t) for t in terms)

        if has_cjk:
            # For CJK queries: prefer exact phrase match, fall back
            # to individual character AND for wider recall.
            # e.g., "小黄" should match "黄色小鸭" (both chars in same field)
            # but not photos where 小 and 黄 are in different fields.
            cjk_terms = []
            original_terms = []  # Full original query words for exact match
            for term in terms:
                if self._has_cjk(term):
                    original_terms.append(term)
                    # Split CJK into individual characters
                    for c in term:
                        if c.strip():
                            cjk_terms.append(c)
                else:
                    cjk_terms.append(term)
                    original_terms.append(term)

            # Step 1: Try exact phrase match first (highest relevance)
            exact_clauses = " OR ".join(
                f"(caption_short LIKE ? OR caption_long LIKE ? "
                f"OR tags LIKE ? OR scene LIKE ? "
                f"OR main_subjects LIKE ?)"
                for _ in original_terms
            )
            exact_params = []
            for term in original_terms:
                pattern = f"%{term}%"
                exact_params.extend([pattern] * 5)

            sql_exact = (
                f"SELECT * FROM photos WHERE {exact_clauses} "
                f"LIMIT ?"
            )
            exact_params.append(limit)
            exact_rows = self.storage.conn.execute(
                sql_exact, exact_params
            ).fetchall()

            if len(exact_rows) >= limit:
                return exact_rows

            # Step 2: Individual character AND — require all chars in
            # the SAME field to avoid cross-field false matches.
            # e.g., 小 in caption + 黄 in tags should NOT match.
            exact_ids = set(r["id"] for r in exact_rows)

            # Build conditions: each field must contain ALL cjk_terms
            fields = [
                "caption_short", "caption_long", "tags",
                "scene", "main_subjects",
            ]
            field_conditions = []
            for field in fields:
                field_and = " AND ".join(
                    f"{field} LIKE ?" for _ in cjk_terms
                )
                field_conditions.append(f"({field_and})")

            or_clause = " OR ".join(field_conditions)

            params = []
            for field in fields:
                for term in cjk_terms:
                    params.append(f"%{term}%")

            # Exclude already-found exact matches
            # IMPORTANT: wrap in parens to avoid AND/OR precedence issues
            if exact_ids:
                placeholders = ",".join(
                    "?" for _ in exact_ids
                )
                or_clause = f"({or_clause}) AND id NOT IN ({placeholders})"
                for eid in exact_ids:
                    params.append(eid)

            remaining = limit - len(exact_rows)
            sql = (
                f"SELECT * FROM photos WHERE {or_clause} "
                f"LIMIT ?"
            )
            params.append(remaining)
            char_rows = self.storage.conn.execute(
                sql, params
            ).fetchall()

            # Step 3: Cross-field AND — require all chars across ANY fields
            # This catches cases like 大 in caption + 楼 in tags.
            if remaining > len(char_rows):
                exact_char_ids = set(r["id"] for r in exact_rows)
                exact_char_ids.update(r["id"] for r in char_rows)

                # Cross-field: all terms across all LIKE conditions OR'd
                all_likes = [
                    f"{f} LIKE ?"
                    for f in fields for _ in cjk_terms
                ]
                # Group per character: each char must appear in ANY field
                cross_groups = []
                for t in cjk_terms:
                    t_likes = " OR ".join(f"{f} LIKE ?" for f in fields)
                    cross_groups.append(f"({t_likes})")
                cross_clause = " AND ".join(cross_groups)

                cross_params = []
                for t in cjk_terms:
                    for _ in fields:
                        cross_params.append(f"%{t}%")

                if exact_char_ids:
                    placeholders = ",".join("?" for _ in exact_char_ids)
                    cross_clause = (
                        f"({cross_clause}) AND id NOT IN ({placeholders})"
                    )
                    for eid in exact_char_ids:
                        cross_params.append(eid)

                rem2 = remaining - len(char_rows)
                sql2 = (
                    f"SELECT * FROM photos WHERE {cross_clause} "
                    f"LIMIT ?"
                )
                cross_params.append(rem2)
                cross_rows = self.storage.conn.execute(
                    sql2, cross_params
                ).fetchall()
            else:
                cross_rows = []

            # Step 4: Partial character match
            # Collect results from previous steps
            collected = exact_rows + char_rows + cross_rows
            collected_ids = set(r["id"] for r in collected)

            if remaining > len(collected) and len(cjk_terms) >= 2:
                rem3 = remaining - len(collected)

                # Compute character frequency in corpus to identify
                # common stop-chars (present in >70% of photos)
                total_all = self.storage.conn.execute(
                    "SELECT COUNT(*) as c FROM photos"
                ).fetchone()["c"] or 1

                def char_freq(ch: str) -> float:
                    likes = " OR ".join(
                        f"{f} LIKE ?" for f in fields
                    )
                    row = self.storage.conn.execute(
                        f"SELECT COUNT(*) as c FROM photos WHERE {likes}",
                        [f"%{ch}%"] * len(fields),
                    ).fetchone()
                    return (row["c"] / total_all) if row else 0

                # Classify chars:
                # - stop: freq > 70% (extremely common, like 一)
                # - absent: freq == 0 (doesn't exist in any photo, like 栋)
                # - content: everything else (meaningful search terms)
                stop_chars = set()
                content_chars = []
                for t in cjk_terms:
                    freq = char_freq(t)
                    if freq > 0.7:
                        stop_chars.add(t)
                    elif freq > 0:
                        content_chars.append(t)

                # Step 4a: Bigram matching — try consecutive 2-char
                # substrings. This catches "大楼" matching photos even
                # when other chars (一, 栋) are absent.
                bigrams = [
                    "".join(cjk_terms[i:i+2])
                    for i in range(len(cjk_terms) - 1)
                ]
                bigram_rows = []
                bigram_ids = set()
                for bg in bigrams:
                    bg_clause = " OR ".join(
                        f"{f} LIKE ?" for f in fields
                    )
                    bg_params = [f"%{bg}%"] * len(fields)
                    bg_rows = self.storage.conn.execute(
                        f"SELECT * FROM photos WHERE {bg_clause} "
                        f"AND id NOT IN ({','.join('?' for _ in collected_ids)})"
                        if collected_ids else
                        f"SELECT * FROM photos WHERE {bg_clause} ",
                        bg_params + (list(collected_ids) if collected_ids else []),
                    ).fetchall()
                    for r in bg_rows:
                        if r["id"] not in bigram_ids and r["id"] not in collected_ids:
                            bigram_rows.append(dict(r, _match_count=max(2, len(cjk_terms))))
                            bigram_ids.add(r["id"])

                for bg_row in bigram_rows:
                    collected_ids.add(bg_row["id"])

                # Step 4b: Content char AND — require all content chars
                # (chars not in stop_chars) to match across any field.
                content_rows = []
                if content_chars:
                    content_conditions = []
                    content_params = []
                    for t in content_chars:
                        likes = " OR ".join(
                            f"{f} LIKE ?" for f in fields
                        )
                        content_conditions.append(f"({likes})")
                        for _ in fields:
                            content_params.append(f"%{t}%")

                    content_clause = " AND ".join(content_conditions)

                    if collected_ids:
                        placeholders = ",".join(
                            "?" for _ in collected_ids
                        )
                        content_clause = (
                            f"({content_clause}) AND id NOT IN "
                            f"({placeholders})"
                        )
                        for eid in collected_ids:
                            content_params.append(eid)

                    content_rows = self.storage.conn.execute(
                        f"SELECT * FROM photos WHERE {content_clause} "
                        f"LIMIT ?",
                        content_params + [rem3 - len(bigram_rows)],
                    ).fetchall()

                    content_rows = [
                        dict(r, _match_count=len(content_chars))
                        for r in content_rows
                    ]

                    for r in content_rows:
                        collected_ids.add(r["id"])

                # Step 4c: Partial char match with weighted scoring
                # Only for content chars. Score = matched_content / total_content
                partial_rows = []
                if content_chars and (
                    len(collected_ids) < remaining
                ):
                    # Build single-char OR for each content char
                    single_likes = []
                    partial_params = []
                    for t in content_chars:
                        for f in fields:
                            single_likes.append(f"{f} LIKE ?")
                            partial_params.append(f"%{t}%")

                    any_clause = " OR ".join(single_likes)

                    if collected_ids:
                        placeholders = ",".join(
                            "?" for _ in collected_ids
                        )
                        any_clause = (
                            f"({any_clause}) AND id NOT IN "
                            f"({placeholders})"
                        )
                        for eid in collected_ids:
                            partial_params.append(eid)

                    generous_limit = rem3 * 5 + 20
                    sql3 = (
                        f"SELECT * FROM photos WHERE {any_clause} "
                        f"LIMIT ?"
                    )
                    partial_params.append(generous_limit)
                    candidate_rows = self.storage.conn.execute(
                        sql3, partial_params
                    ).fetchall()

                    # Compute IDF weights: rarer chars contribute more
                    total_all = self.storage.conn.execute(
                        "SELECT COUNT(*) as c FROM photos"
                    ).fetchone()["c"] or 1

                    def char_freq(ch: str) -> float:
                        likes = " OR ".join(
                            f"{f} LIKE ?" for f in fields
                        )
                        row = self.storage.conn.execute(
                            f"SELECT COUNT(*) as c FROM photos "
                            f"WHERE {likes}",
                            [f"%{ch}%"] * len(fields),
                        ).fetchone()
                        return (row["c"] / total_all) if row else 0

                    import math
                    idf_weights = {
                        t: math.log(
                            1.0 + (1.0 - min(char_freq(t), 0.99))
                            / max(char_freq(t), 0.01)
                        )
                        for t in content_chars
                    }

                    def score_row(row):
                        text = " ".join(
                            str(row.get(f, "")) for f in fields
                        )
                        matched = [
                            t for t in content_chars
                            if t in text
                        ]
                        return (
                            len(matched),  # primary: count
                            sum(idf_weights.get(t, 1.0)
                                for t in matched),  # secondary: weight
                        )

                    scored = [
                        (r, *score_row(r))
                        for r in candidate_rows
                    ]
                    min_match = max(
                        1, (len(content_chars) + 1) // 2
                    )
                    scored = [
                        (r, c, w) for r, c, w in scored
                        if c >= min_match
                    ]
                    # Sort by count DESC, then by weight DESC
                    scored.sort(key=lambda x: (-x[1], -x[2]))

                    partial_rows = [
                        dict(r, _match_count=c)
                        for r, c, w in scored[
                            :rem3 - len(bigram_rows)
                              - len(content_rows)
                        ]
                    ]

                return (
                    collected + bigram_rows +
                    content_rows + partial_rows
                )

            return collected

        else:
            # For English queries: use FTS5 with BM25 ranking
            fts5_query = " ".join(f"+{term}" for term in terms)
            try:
                rows = self.storage.conn.execute(
                    """
                    SELECT p.*, pf.rank as fts_rank
                    FROM photos_fts pf
                    JOIN photos p ON p.id = pf.rowid
                    WHERE photos_fts MATCH ?
                    ORDER BY pf.rank
                    LIMIT ?
                    """,
                    (fts5_query, limit),
                ).fetchall()

                if rows:
                    return rows
            except Exception:
                logger.debug(
                    "FTS5 query failed, falling back to LIKE: %s", query
                )

            # Fallback to LIKE with OR
            like_clauses = " OR ".join(
                f"(caption_short LIKE ? OR caption_long LIKE ? "
                f"OR tags LIKE ? OR scene LIKE ? "
                f"OR main_subjects LIKE ?)"
                for _ in terms
            )
            params = []
            for term in terms:
                pattern = f"%{term}%"
                params.extend([pattern] * 5)

            sql = f"SELECT * FROM photos WHERE {like_clauses} LIMIT ?"
            params.append(limit)
            rows = self.storage.conn.execute(sql, params).fetchall()

            return rows

    def _result_from_row(
        self, row: dict, rank: int, score: float,
        search_type: str, matched_fields: Optional[list[str]] = None,
    ) -> SearchResult:
        """Convert a database row to a SearchResult."""
        # Parse JSON fields if they're strings
        def _parse_json(val: Any) -> Any:
            if isinstance(val, str):
                import json
                try:
                    return json.loads(val)
                except (json.JSONDecodeError, TypeError):
                    return [val] if val else []
            return val or []

        tags = _parse_json(row.get("tags"))
        subjects = _parse_json(row.get("main_subjects"))
        file_path = row.get("file_path", "")
        file_name = Path(file_path).name if file_path else ""

        return SearchResult(
            rank=rank,
            photo_id=row.get("id", 0),
            file_path=file_path,
            file_name=file_name,
            caption_short=row.get("caption_short") or "",
            caption_long=row.get("caption_long") or "",
            scene=row.get("scene") or "",
            tags=tags if isinstance(tags, list) else [],
            main_subjects=subjects if isinstance(subjects, list) else [],
            score=score,
            matched_fields=matched_fields or ["text"],
            search_type=search_type,
        )

    def search(
        self, query: str, limit: int = DEFAULT_LIMIT,
        threshold: int = DEFAULT_THRESHOLD,
        force_vector: bool = False,
        force_llm: bool = False,
    ) -> SearchResults:
        """Execute a two-stage search.

        Stage 1: FTS5 text search (always runs).
        Stage 2: CLIP vector search (only if text results < threshold
                 OR force_vector is True).

        Args:
            query: Natural language search query.
            limit: Maximum results to return.
            threshold: If text results >= threshold, skip vector search.
            force_vector: Skip text search and use only vector.
            force_llm: Use LLM-assisted search (P3 feature).

        Returns:
            SearchResults with matched photos.
        """
        start_time = time.time()
        results = SearchResults(query=query)
        results.clip_available = self.clip_available

        sanitized = self._sanitize_query(query)
        if not sanitized:
            results.duration_ms = (time.time() - start_time) * 1000
            return results

        # Stage 1: FTS5 text search
        text_rows = self._fts_search(sanitized, limit)
        # Determine total CJK chars for partial match scoring
        _cjk_count = sum(
            1 for c in sanitized if "\u4e00" <= c <= "\u9fff"
        ) if any(
            "\u4e00" <= c <= "\u9fff" for c in sanitized
        ) else 0
        text_results = [
            self._result_from_row(
                row, i + 1,
                score=max(0.0, min(1.0, (
                    float(row.get("_match_count", 1))
                    / max(_cjk_count, 1)
                ))) if row.get("_match_count") is not None
                else max(0.0, 1.0 + float(row.get("fts_rank", 0))),
                search_type="text",
            )
            for i, row in enumerate(text_rows)
        ]

        # Decide whether to run vector search
        run_vector = (
            force_vector
            or (len(text_results) < threshold and self.clip_available)
        )

        if not run_vector:
            results.results = text_results[:limit]
            results.total_count = len(results.results)
            results.search_type = "text"
            results.duration_ms = (time.time() - start_time) * 1000
            return results

        # Stage 2: Vector search
        if not self.clip_available:
            results.results = text_results[:limit]
            results.total_count = len(results.results)
            results.search_type = "text"
            results.duration_ms = (time.time() - start_time) * 1000
            return results
            try:
                llm_results = self._llm_assisted_search(sanitized)
                if llm_results:
                    # Merge text + LLM results, dedup by file_path
                    existing_paths = set(
                        r.file_path for r in results.results
                    )
                    for r in llm_results:
                        if r.file_path not in existing_paths:
                            results.results.append(r)
                            existing_paths.add(r.file_path)
                    results.results = results.results[:limit]
                    for i, r in enumerate(results.results):
                        r.rank = i + 1
                    results.total_count = len(results.results)
                    results.search_type = "llm-assisted"
                    logger.info(
                        "LLM expansion added %d results for: %s",
                        len(results.results) - (
                            len(text_results[:limit])
                            if not self.clip_available
                            else 0
                        ), query,
                    )
            except Exception as e:
                logger.error("LLM fallback failed: %s", e)

        if not self.clip_available or force_llm:
            results.duration_ms = (
                time.time() - start_time
            ) * 1000
            return results

        try:
            from albumind.embedding import embed_query
            import numpy as np

            # Get candidate photos
            if text_results and not force_vector:
                # Re-rank text candidates using vector similarity
                candidate_rows = text_rows
            else:
                # Full corpus vector search
                cursor = self.storage.conn.execute(
                    "SELECT * FROM photos WHERE embedding IS NOT NULL"
                )
                candidate_rows = cursor.fetchall()

            if not candidate_rows:
                results.results = text_results[:limit]
                results.total_count = len(results.results)
                results.search_type = "text"
                results.duration_ms = (time.time() - start_time) * 1000
                return results

            query_embedding_bytes = embed_query(sanitized)
            if query_embedding_bytes is None:
                raise RuntimeError(
                    "Failed to generate query embedding"
                )
            query_vec = np.frombuffer(
                query_embedding_bytes, dtype=np.float32
            )

            # Compute cosine similarity against each candidate
            vector_results = []
            for row in candidate_rows:
                embed_blob = row.get("embedding")
                if not embed_blob:
                    continue

                photo_vec = np.frombuffer(
                    embed_blob, dtype=np.float32
                )
                if len(photo_vec) != 512:
                    continue

                similarity = float(
                    np.dot(query_vec, photo_vec)
                    / (np.linalg.norm(query_vec)
                       * np.linalg.norm(photo_vec))
                )
                # Clamp to [0, 1]
                similarity = max(0.0, min(1.0, similarity))
                vector_results.append((similarity, row))

            # Sort by similarity descending
            vector_results.sort(key=lambda x: x[0], reverse=True)

            # Merge text and vector scores if we have both
            if text_results and not force_vector:
                # Hybrid scoring: combine text rank and vector similarity
                text_by_id = {}
                for i, row in enumerate(text_rows):
                    text_by_id[row["id"]] = (
                        1.0 - float(row.get("fts_rank", 0))
                    )

                merged: dict[int, SearchResult] = {}
                for score, row in vector_results:
                    photo_id = row["id"]
                    text_score = text_by_id.get(photo_id, 0.0)
                    combined = (
                        TEXT_SCORE_WEIGHT * text_score
                        + VECTOR_SCORE_WEIGHT * score
                    ) / (TEXT_SCORE_WEIGHT + VECTOR_SCORE_WEIGHT)
                    merged[photo_id] = self._result_from_row(
                        row, 0, combined, "hybrid",
                        matched_fields=["text", "vector"],
                    )

                results.results = sorted(
                    merged.values(), key=lambda r: r.score, reverse=True
                )[:limit]
                results.search_type = "hybrid"
            else:
                # Pure vector results
                vector_results_list = []
                for i, (score, row) in enumerate(
                    vector_results[:limit]
                ):
                    vector_results_list.append(
                        self._result_from_row(
                            row, i + 1, score, "vector",
                            matched_fields=["vector"],
                        )
                    )
                results.results = vector_results_list
                results.search_type = "vector"

            # Assign ranks after sorting
            for i, r in enumerate(results.results):
                r.rank = i + 1

        except Exception as e:
            logger.error("Vector search failed: %s", e)
            # Fall back to text results
            results.results = text_results[:limit]
            results.search_type = "text"

        results.total_count = len(results.results)
        results.duration_ms = (time.time() - start_time) * 1000

        return results

    def deepseek_search(
        self, query: str, limit: int = 20
    ) -> list[DeepSeekSearchResult]:
        """Search photos using DeepSeek V4 Flash semantic ranking.

        Sends all photo metadata to DeepSeek API and returns
        ranked results with explanations.

        Args:
            query: Natural language search query.
            limit: Maximum results to return.

        Returns:
            List of DeepSeekSearchResult sorted by relevance.
            Empty list if API key missing or API call fails.
        """
        from albumind.config import load_config

        cfg = load_config()
        api_key = cfg.search.deepseek_api_key
        model = cfg.search.deepseek_model
        base_url = cfg.search.deepseek_base_url.rstrip("/")

        if not api_key:
            logger.warning(
                "deepseek_search: API key not configured"
            )
            return []

        # Load photo metadata
        rows = self.storage.conn.execute(
            "SELECT id, file_path, caption_short, "
            "caption_long, tags, scene, main_subjects, "
            "activities, people_count FROM photos"
        ).fetchall()

        if not rows:
            return []

        # Build photo list for prompt (truncated for token efficiency)
        photos_json = []
        for r in rows:
            photos_json.append({
                "photo_id": r["id"],
                "caption_short": (r["caption_short"] or "")[:100],
                "tags": (
                    json.loads(r["tags"])
                    if isinstance(r["tags"], str)
                    else (r["tags"] or [])
                )[:8],
                "scene": r["scene"] or "",
                "subjects": (
                    json.loads(r["main_subjects"])
                    if isinstance(r["main_subjects"], str)
                    else (r["main_subjects"] or [])
                )[:5],
                "people": r["people_count"] or 0,
            })

        prompt = (
            "You are a photo search assistant. "
            f"A user searched for: '{query}'\n\n"
            "Given the following photos, rank them by relevance "
            "to the search query. Consider caption, tags, scene, "
            "subjects, and people count.\n"
            "Return ONLY a valid JSON array. "
            "No markdown, no explanation outside the JSON.\n"
            "Each item must have: photo_id (int), "
            "relevance_score (float 0.0-1.0), "
            "explanation (str, one short Chinese sentence).\n"
            f"Photos: {json.dumps(photos_json, ensure_ascii=False)}"
        )

        try:
            import httpx

            with httpx.Client(timeout=30.0) as client:
                resp = client.post(
                    f"{base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model,
                        "messages": [
                            {
                                "role": "user",
                                "content": prompt,
                            }
                        ],
                        "max_tokens": 4096,
                        "temperature": 0.1,
                        "response_format": {
                            "type": "json_object"
                        },
                    },
                )

            if resp.status_code != 200:
                logger.error(
                    "DeepSeek API error: %d %s",
                    resp.status_code, resp.text[:200],
                )
                return []

            result = resp.json()
            content = result["choices"][0]["message"]["content"]

            # Parse JSON (handle markdown code fences if present)
            content = content.strip()
            if content.startswith("```"):
                lines = content.split("\n")
                if len(lines) > 2:
                    content = "\n".join(lines[1:-1])
                content = content.strip()

            ranking = json.loads(content)
            if isinstance(ranking, dict):
                # response_format json_object wraps in {}
                for v in ranking.values():
                    if isinstance(v, list):
                        ranking = v
                        break

            if not isinstance(ranking, list):
                return []

            # Build file_path lookup
            path_map = {}
            for r in rows:
                path_map[r["id"]] = r["file_path"]

            results_list = []
            for item in ranking[:limit]:
                pid = item.get("photo_id", 0)
                fp = path_map.get(pid, "")
                fname = Path(fp).name if fp else ""
                caption = ""
                for r in rows:
                    if r["id"] == pid:
                        caption = r["caption_short"] or ""
                        break
                results_list.append(DeepSeekSearchResult(
                    photo_id=pid,
                    file_path=fp,
                    file_name=fname,
                    caption_short=caption,
                    relevance_score=min(
                        1.0, max(0.0,
                                 item.get("relevance_score", 0))
                    ),
                    explanation=item.get("explanation", ""),
                ))

            results_list.sort(
                key=lambda x: -x.relevance_score
            )
            return results_list

        except Exception as e:
            logger.error(
                "DeepSeek search failed: %s", e
            )
            return []

    def open_photo(self, file_path: str) -> bool:
        """Open a photo with the system image viewer.

        Args:
            file_path: Absolute path to the photo file.

        Returns:
            True if the photo was opened successfully.
        """
        path = Path(file_path)
        if not path.exists():
            logger.error("Photo not found: %s", file_path)
            return False

        try:
            if sys.platform == "linux":
                subprocess.run(
                    ["xdg-open", str(path)], check=True
                )
            elif sys.platform == "darwin":
                subprocess.run(["open", str(path)], check=True)
            elif sys.platform == "win32":
                subprocess.run(["start", str(path)], shell=True)
            else:
                logger.error(
                    "Unsupported platform: %s", sys.platform
                )
                return False
            return True
        except subprocess.CalledProcessError as e:
            logger.error(
                "Failed to open photo: %s", e
            )
            return False
        except FileNotFoundError:
            logger.error(
                "No system viewer found (xdg-open not installed)"
            )
            return False

    def close(self) -> None:
        """Close the database connection."""
        self.storage.close()
