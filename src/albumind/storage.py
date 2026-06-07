"""SQLite storage layer for the indexing pipeline.

Provides database initialization, CRUD operations for photos and sessions,
and checkpoint/resume support.
"""

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from albumind.models import (
    IndexingSession,
    Photo,
    ProcessingResult,
)


def _dict_factory(cursor: sqlite3.Cursor, row: sqlite3.Row) -> dict:
    """Convert SQLite row to dict, handling None JSON fields."""
    result = {}
    for idx, col in enumerate(cursor.description):
        value = row[idx]
        # Try parsing JSON strings back to lists for display
        if isinstance(value, str) and col[0] in (
            "tags",
            "main_subjects",
            "activities",
            "style_labels",
            "quality_flags",
        ):
            try:
                value = json.loads(value)
            except (json.JSONDecodeError, TypeError):
                pass
        result[col[0]] = value
    return result


class Storage:
    """Manages the SQLite database for photo metadata."""

    def __init__(self, db_path: str):
        self.db_path = str(Path(db_path).resolve())
        self.conn: Optional[sqlite3.Connection] = None

    def initialize(self) -> None:
        """Create the database and tables if they don't exist."""
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = _dict_factory
        self.conn.execute("PRAGMA journal_mode=WAL;")
        self.conn.execute("PRAGMA foreign_keys=ON;")

        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS photos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_path TEXT NOT NULL,
                file_hash TEXT NOT NULL,
                file_size INTEGER,
                file_format TEXT,
                taken_at TEXT,
                gps_lat REAL,
                gps_lng REAL,
                camera_model TEXT,
                processing_state TEXT NOT NULL DEFAULT 'pending',

                -- Annotation fields (populated after LLM call)
                caption_short TEXT,
                caption_long TEXT,
                scene TEXT,
                tags TEXT,
                main_subjects TEXT,
                activities TEXT,
                style_labels TEXT,
                quality_flags TEXT,
                people_count INTEGER,
                embedding BLOB,
                llm_provider TEXT,
                annotation_version INTEGER DEFAULT 1,
                annotated_at TEXT,

                -- Timestamps
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE UNIQUE INDEX IF NOT EXISTS idx_photos_hash
                ON photos(file_hash);
            CREATE INDEX IF NOT EXISTS idx_photos_state
                ON photos(processing_state);
            CREATE INDEX IF NOT EXISTS idx_photos_path
                ON photos(file_path);

            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_dir TEXT NOT NULL,
                db_path TEXT NOT NULL,
                llm_provider TEXT,
                llm_model TEXT,
                batch_size INTEGER DEFAULT 1,
                started_at TEXT,
                completed_at TEXT,
                total_photos INTEGER DEFAULT 0,
                processed INTEGER DEFAULT 0,
                failed INTEGER DEFAULT 0,
                skipped INTEGER DEFAULT 0
            );
        """)
        self.conn.commit()

        # Create FTS5 virtual table for full-text search (Phase 2)
        self.ensure_fts()

    def close(self) -> None:
        """Close the database connection."""
        if self.conn:
            self.conn.close()
            self.conn = None

    def save_photo(self, photo: Photo) -> int:
        """Insert or update a photo record.

        Args:
            photo: Photo model with fields populated.

        Returns:
            The photo ID (new or existing).
        """
        if not self.conn:
            raise RuntimeError("Database not initialized")

        # Convert list fields to JSON strings for storage
        tags_json = photo.tags if isinstance(photo.tags, str) else (
            json.dumps(photo.tags, ensure_ascii=False)
            if photo.tags is not None else None
        )
        main_subjects_json = (
            json.dumps(photo.main_subjects, ensure_ascii=False)
            if isinstance(photo.main_subjects, list)
            else photo.main_subjects
        )
        activities_json = (
            json.dumps(photo.activities, ensure_ascii=False)
            if isinstance(photo.activities, list)
            else photo.activities
        )
        style_labels_json = (
            json.dumps(photo.style_labels, ensure_ascii=False)
            if isinstance(photo.style_labels, list)
            else photo.style_labels
        )
        quality_flags_json = (
            json.dumps(photo.quality_flags, ensure_ascii=False)
            if isinstance(photo.quality_flags, list)
            else photo.quality_flags
        )

        now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

        # Check if photo already exists by hash
        existing = self.conn.execute(
            "SELECT id FROM photos WHERE file_hash = ?",
            (photo.file_hash,),
        ).fetchone()

        if existing:
            # Update existing record
            self.conn.execute(
                """
                UPDATE photos SET
                    file_path = ?, file_size = ?, file_format = ?,
                    taken_at = ?, gps_lat = ?, gps_lng = ?,
                    camera_model = ?, processing_state = ?,
                    caption_short = ?, caption_long = ?, scene = ?,
                    tags = ?, main_subjects = ?, activities = ?,
                    style_labels = ?, quality_flags = ?,
                    people_count = ?, embedding = ?,
                    llm_provider = ?, annotation_version = ?,
                    annotated_at = ?, updated_at = ?
                WHERE file_hash = ?
                """,
                (
                    photo.file_path,
                    photo.file_size,
                    photo.file_format,
                    photo.taken_at,
                    photo.gps_lat,
                    photo.gps_lng,
                    photo.camera_model,
                    photo.processing_state,
                    photo.caption_short,
                    photo.caption_long,
                    photo.scene,
                    tags_json,
                    main_subjects_json,
                    activities_json,
                    style_labels_json,
                    quality_flags_json,
                    photo.people_count,
                    photo.embedding,
                    photo.llm_provider,
                    photo.annotation_version,
                    photo.annotated_at or now,
                    now,
                    photo.file_hash,
                ),
            )
            photo_id = existing["id"]
        else:
            # Insert new record
            cursor = self.conn.execute(
                """
                INSERT INTO photos (
                    file_path, file_hash, file_size, file_format,
                    taken_at, gps_lat, gps_lng, camera_model,
                    processing_state, caption_short, caption_long,
                    scene, tags, main_subjects, activities,
                    style_labels, quality_flags, people_count,
                    embedding, llm_provider, annotation_version,
                    annotated_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                          ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    photo.file_path,
                    photo.file_hash,
                    photo.file_size,
                    photo.file_format,
                    photo.taken_at,
                    photo.gps_lat,
                    photo.gps_lng,
                    photo.camera_model,
                    photo.processing_state,
                    photo.caption_short,
                    photo.caption_long,
                    photo.scene,
                    tags_json,
                    main_subjects_json,
                    activities_json,
                    style_labels_json,
                    quality_flags_json,
                    photo.people_count,
                    photo.embedding,
                    photo.llm_provider,
                    photo.annotation_version,
                    photo.annotated_at,
                    now,
                    now,
                ),
            )
            photo_id = cursor.lastrowid

        self.conn.commit()
        return photo_id

    def save_session(self, session: IndexingSession) -> int:
        """Insert a new indexing session.

        Args:
            session: IndexingSession model.

        Returns:
            The session ID.
        """
        if not self.conn:
            raise RuntimeError("Database not initialized")

        cursor = self.conn.execute(
            """
            INSERT INTO sessions (
                source_dir, db_path, llm_provider, llm_model,
                batch_size, started_at, completed_at,
                total_photos, processed, failed, skipped
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session.source_dir,
                session.db_path,
                session.llm_provider,
                session.llm_model,
                session.batch_size,
                session.started_at,
                session.completed_at,
                session.total_photos,
                session.processed,
                session.failed,
                session.skipped,
            ),
        )
        self.conn.commit()
        return cursor.lastrowid

    def update_session(self, session: IndexingSession) -> None:
        """Update an existing session record."""
        if not self.conn or session.id is None:
            raise RuntimeError("Database not initialized or session has no ID")

        self.conn.execute(
            """
            UPDATE sessions SET
                completed_at = ?, total_photos = ?,
                processed = ?, failed = ?, skipped = ?
            WHERE id = ?
            """,
            (
                session.completed_at,
                session.total_photos,
                session.processed,
                session.failed,
                session.skipped,
                session.id,
            ),
        )
        self.conn.commit()

    def get_photo_by_hash(self, file_hash: str) -> Optional[Photo]:
        """Look up a photo by its file hash."""
        if not self.conn:
            raise RuntimeError("Database not initialized")

        row = self.conn.execute(
            "SELECT * FROM photos WHERE file_hash = ?",
            (file_hash,),
        ).fetchone()
        if row:
            return Photo(**row)
        return None

    def get_all_photos(self) -> list[Photo]:
        """Get all photos in the database."""
        if not self.conn:
            raise RuntimeError("Database not initialized")

        rows = self.conn.execute(
            "SELECT * FROM photos"
        ).fetchall()
        return [Photo(**row) for row in rows]

    def get_pending_photos(self) -> list[Photo]:
        """Get all photos in pending or failed state."""
        if not self.conn:
            raise RuntimeError("Database not initialized")

        rows = self.conn.execute(
            "SELECT * FROM photos WHERE processing_state IN ('pending', 'failed')"
        ).fetchall()
        return [Photo(**row) for row in rows]

    def update_state(
        self, photo_id: int, state: str
    ) -> None:
        """Atomically update a photo's processing state."""
        if not self.conn:
            raise RuntimeError("Database not initialized")

        now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        self.conn.execute(
            """
            UPDATE photos SET
                processing_state = ?, updated_at = ?
            WHERE id = ?
            """,
            (state, now, photo_id),
        )
        self.conn.commit()

    def get_stats(self) -> dict[str, Any]:
        """Get indexing statistics for the status command."""
        if not self.conn:
            raise RuntimeError("Database not initialized")

        total = self.conn.execute(
            "SELECT COUNT(*) as c FROM photos"
        ).fetchone()["c"]

        indexed = self.conn.execute(
            "SELECT COUNT(*) as c FROM photos WHERE processing_state = 'done'"
        ).fetchone()["c"]

        pending = self.conn.execute(
            "SELECT COUNT(*) as c FROM photos WHERE processing_state = 'pending'"
        ).fetchone()["c"]

        failed = self.conn.execute(
            "SELECT COUNT(*) as c FROM photos WHERE processing_state = 'failed'"
        ).fetchone()["c"]

        stale = self.conn.execute(
            "SELECT COUNT(*) as c FROM photos WHERE processing_state = 'stale'"
        ).fetchone()["c"]

        last_indexed = self.conn.execute(
            "SELECT MAX(annotated_at) as last FROM photos WHERE annotated_at IS NOT NULL"
        ).fetchone()["last"]

        return {
            "total": total,
            "indexed": indexed,
            "pending": pending,
            "failed": failed,
            "stale": stale,
            "last_indexed": last_indexed or "N/A",
        }

    def ensure_fts(self) -> None:
        """Create the FTS5 virtual table and sync triggers."""
        if not self.conn:
            raise RuntimeError("Database not initialized")

        self.conn.executescript("""
            CREATE VIRTUAL TABLE IF NOT EXISTS photos_fts USING fts5(
                caption_short,
                caption_long,
                tags,
                scene,
                main_subjects,
                content='photos',
                content_rowid='id',
                tokenize='unicode61'
            );

            CREATE TRIGGER IF NOT EXISTS photos_ai AFTER INSERT ON photos BEGIN
                INSERT INTO photos_fts(rowid, caption_short, caption_long, tags, scene, main_subjects)
                VALUES (new.id, new.caption_short, new.caption_long, new.tags, new.scene, new.main_subjects);
            END;

            CREATE TRIGGER IF NOT EXISTS photos_ad AFTER DELETE ON photos BEGIN
                INSERT INTO photos_fts(photos_fts, rowid, caption_short, caption_long, tags, scene, main_subjects)
                VALUES ('delete', old.id, old.caption_short, old.caption_long, old.tags, old.scene, old.main_subjects);
            END;

            CREATE TRIGGER IF NOT EXISTS photos_au AFTER UPDATE ON photos BEGIN
                INSERT INTO photos_fts(photos_fts, rowid, caption_short, caption_long, tags, scene, main_subjects)
                VALUES ('delete', old.id, old.caption_short, old.caption_long, old.tags, old.scene, old.main_subjects);
                INSERT INTO photos_fts(rowid, caption_short, caption_long, tags, scene, main_subjects)
                VALUES (new.id, new.caption_short, new.caption_long, new.tags, new.scene, new.main_subjects);
            END;
        """)
        self.conn.commit()

    def backfill_fts(self) -> int:
        """Backfill existing photos into the FTS5 index.

        Returns:
            Number of rows backfilled.
        """
        if not self.conn:
            raise RuntimeError("Database not initialized")

        cursor = self.conn.execute(
            "SELECT id, caption_short, caption_long, tags, scene, main_subjects "
            "FROM photos WHERE id NOT IN ("
            "  SELECT rowid FROM photos_fts"
            ")"
        )
        rows = cursor.fetchall()
        if not rows:
            return 0

        for row in rows:
            self.conn.execute(
                "INSERT INTO photos_fts(rowid, caption_short, caption_long, tags, scene, main_subjects) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (row["id"], row["caption_short"], row["caption_long"],
                 row["tags"], row["scene"], row["main_subjects"]),
            )
        self.conn.commit()
        return len(rows)

