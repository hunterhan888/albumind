"""Search engine for natural language photo search.

Provides two-stage search: Level 1 (FTS5 text matching) → Level 2
(CLIP vector similarity). Falls back gracefully if CLIP is unavailable.
"""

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

            # Return exact matches first, then character-level matches
            return exact_rows + char_rows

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
        text_results = [
            self._result_from_row(
                row, i + 1,
                score=max(0.0, 1.0 + float(row.get("fts_rank", 0))),
                search_type="text",
            )
            for i, row in enumerate(text_rows)
        ]

        # Stage 1.5: LLM semantic expansion (if text results < threshold)
        # This replaces CLIP vector search for understanding complex/natural
        # queries like "胖的照片" or "戴着花"
        run_semantic = (
            len(text_results) < threshold
            and not force_vector
            and not force_llm
        )

        if run_semantic:
            expanded_keywords = self._expand_query_with_llm(sanitized)
            if expanded_keywords:
                logger.info(
                    "LLM expanded query: %s → %s",
                    sanitized, expanded_keywords
                )
                # Run FTS5 search with expanded keywords
                expanded_rows = self._fts_search(
                    expanded_keywords, limit
                )
                expanded_results = [
                    self._result_from_row(
                        row, i + 1,
                        score=max(
                            0.0, 1.0 + float(row.get("fts_rank", 0))
                        ),
                        search_type="semantic",
                        matched_fields=["扩", "语"],
                    )
                    for i, row in enumerate(expanded_rows)
                ]

                # Merge: text + semantic, deduplicated by file_hash
                seen_hashes = set(r.file_path for r in text_results)
                all_results = list(text_results)
                for r in expanded_results:
                    if r.file_path not in seen_hashes:
                        seen_hashes.add(r.file_path)
                        all_results.append(r)

                text_results = all_results[:limit]
                results.search_type = "semantic"

        # Return results (vector search removed — replaced by LLM expansion)
        results.results = text_results[:limit]
        results.total_count = len(results.results)
        results.duration_ms = (time.time() - start_time) * 1000

        # LLM-assisted search (P3)
        if force_llm:
            results.llm_fallback_used = True
            logger.warning(
                "LLM fallback triggered for query: %s", query
            )
            try:
                llm_results = self._llm_assisted_search(sanitized)
                if llm_results:
                    results.results = (
                        results.results + llm_results
                    )[:limit]
                    results.search_type = "llm-assisted"
                    for i, r in enumerate(results.results):
                        r.rank = i + 1
                    results.total_count = len(results.results)
            except Exception as e:
                logger.error("LLM fallback failed: %s", e)

        return results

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

    def _llm_assisted_search(
        self, query: str
    ) -> list[SearchResult]:
        """Use LLM to reinterpret query and generate better keywords.

        Uses the Phase 1 QwenProvider to expand the user's query
        into better search keywords, then re-runs FTS5 search.
        """
        logger.info("LLM fallback: reinterpreting query: %s", query)

        try:
            from albumind.annotator import AnnotationPrompt
            from albumind.annotator.providers.qwen import (
                QwenProvider
            )

            provider = QwenProvider()
            import json

            # Use text-only LLM call to expand query
            llm_prompt = (
                "You are a photo search assistant. A user searched for: "
                f"'{query}'\n\n"
                "Generate 5-10 search keywords or phrases that would "
                "help find matching photos. Consider captions, tags, "
                "scenes, and subjects.\n"
                "Return ONLY a JSON array of strings, e.g.: "
                '["keyword1", "keyword2", ...]'
            )

            import httpx
            import os

            api_key = os.environ.get("OPENROUTER_API_KEY")
            if not api_key:
                logger.warning(
                    "OPENROUTER_API_KEY not set, skipping LLM fallback"
                )
                return []

            payload = {
                "model": "qwen/qwen3-vl-8b-instruct",
                "messages": [
                    {
                        "role": "user",
                        "content": llm_prompt,
                    }
                ],
                "max_tokens": 256,
                "temperature": 0.3,
            }

            with httpx.Client(timeout=30.0) as client:
                response = client.post(
                    "https://openrouter.ai/api/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )

            if response.status_code != 200:
                logger.error(
                    "LLM fallback API error: %d",
                    response.status_code,
                )
                return []

            result = response.json()
            content = result["choices"][0]["message"]["content"]

            # Parse JSON array from response
            content = content.strip()
            if content.startswith("```"):
                lines = content.split("\n")
                if len(lines) > 2:
                    content = "\n".join(lines[1:-1])
            content = content.strip()

            keywords = json.loads(content)
            if not isinstance(keywords, list):
                return []

            # Join keywords into a single search query
            expanded_query = " ".join(
                str(k) for k in keywords[:5]
            )
            logger.info(
                "LLM expanded query: %s", expanded_query
            )

            # Run FTS5 search with expanded query
            rows = self._fts_search(expanded_query, DEFAULT_LIMIT)
            return [
                self._result_from_row(
                    row, i + 1,
                    score=max(
                        0.0, 1.0 + float(row.get("fts_rank", 0))
                    ),
                    search_type="llm-assisted",
                    matched_fields=["llm"],
                )
                for i, row in enumerate(rows)
            ]

        except Exception as e:
            logger.error("LLM fallback failed: %s", e)
            return []

    def _expand_query_with_llm(
        self, query: str
    ) -> str:
        """Use LLM to expand a natural language query into search keywords.

        For queries like "胖的时候" or "戴着花", the LLM generates
        relevant keywords that can be used for text search.

        Returns:
            Expanded query string, or empty string if LLM unavailable.
        """
        import os
        api_key = os.environ.get("OPENROUTER_API_KEY")
        if not api_key:
            # Also check config file
            try:
                from albumind.config import load_config
                cfg = load_config()
                qwen_cfg = cfg.llm.providers.get("qwen", {})
                api_key = getattr(qwen_cfg, "api_key", None)
            except Exception:
                pass

        if not api_key:
            return ""

        try:
            import httpx
            import json

            prompt = (
                "你是一个照片搜索助手。用户想找一张照片，"
                f"他的描述是：'{query}'\n\n"
                "请分析这句话，提取 3-8 个最可能出现在照片标注中的关键词。"
                "要求：\n"
                "1. 关键词应该是照片描述中可能出现的实际词汇"
                "（如场景、物体、动作、人物特征等）\n"
                "2. 考虑同义词和近义词\n"
                f"3. 直接返回关键词，用空格分隔，不要任何解释\n\n"
                "例如：\n"
                "用户说：'我以前胖的照片' → 胖 减肥前 体重 变化 以前\n"
                "用户说：'戴着花的照片' → 花 花朵 戴花 头花 装饰\n"
                "用户说：'看起来很累' → 累 疲惫 困 打哈欠 休息\n"
                "用户说：'光线好看的照片' → 光线 光影 逆光 黄昏 金色\n"
            )

            payload = {
                "model": "qwen/qwen3-vl-8b-instruct",
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 128,
                "temperature": 0.3,
            }

            with httpx.Client(timeout=15.0) as client:
                response = client.post(
                    "https://openrouter.ai/api/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )

            if response.status_code != 200:
                logger.warning(
                    "LLM expansion failed: HTTP %d",
                    response.status_code,
                )
                return ""

            result = response.json()
            content = result["choices"][0]["message"]["content"].strip()

            # Clean up response - should be space-separated keywords
            # Remove any markdown or extra text
            content = content.replace("\n", " ").replace(",", " ")
            # Keep only meaningful keywords (2+ chars in Chinese, 3+ in English)
            words = []
            for w in content.split():
                w = w.strip().strip('"\'"')
                if len(w) >= 2 or any(
                    ord(c) > 0x4E00 for c in w
                ):
                    words.append(w)

            result_query = " ".join(words[:8])
            logger.info(
                "LLM expanded query: '%s' → '%s'",
                query, result_query,
            )
            return result_query

        except Exception as e:
            logger.debug("LLM expansion failed: %s", e)
            return ""

    def close(self) -> None:
        """Close the database connection."""
        self.storage.close()
