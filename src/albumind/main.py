"""CLI entry point for Albumind.

Provides the `albumind index` and `albumind status` commands.
"""

import logging
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Optional

import click

from albumind.annotator import AnnotationError
from albumind.config import load_config
from albumind.exif import extract_exif
from albumind.models import IndexingSession, ProcessingResult
from albumind.scanner import scan_directory
from albumind.storage import Storage


def _setup_logging(verbose: bool) -> None:
    """Configure logging for the CLI."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(levelname)s: %(message)s",
        stream=sys.stderr,
    )


def _get_annotator(provider_name: str, model: Optional[str] = None):
    """Get an annotator instance for the given provider."""
    config = load_config()
    provider_config = config.llm.providers.get(provider_name)
    api_key = getattr(provider_config, "api_key", None) if provider_config else None
    base_url = getattr(provider_config, "base_url", None) if provider_config else None
    model_name = model or (
        getattr(provider_config, "model", None) if provider_config else None
    )

    if provider_name == "qwen":
        from albumind.annotator.providers.qwen import QwenProvider
        return QwenProvider(
            api_key=api_key,
            model=model_name or "qwen3-vl-plus",
            base_url=base_url or "https://dashscope.aliyuncs.com/compatible-mode/v1",
        )
    elif provider_name == "kimi":
        from albumind.annotator.providers.kimi import KimiProvider
        return KimiProvider(
            api_key=api_key,
            model=model_name or "kimi-k2.6",
            base_url=base_url or "https://api.moonshot.cn/v1",
        )
    elif provider_name == "minimax":
        from albumind.annotator.providers.minimax import MiniMaxProvider
        return MiniMaxProvider(
            api_key=api_key,
            model=model_name or "MiniMax-VL-01",
            base_url=base_url or "https://api.minimax.chat/v1",
        )
    elif provider_name == "local":
        from albumind.annotator.providers.local import LocalProvider
        return LocalProvider(
            api_key=api_key,
            model=model_name or "qwen2-vl:7b",
            base_url=base_url or "http://localhost:11434/v1",
        )
    else:
        raise click.ClickException(
            f"Unknown provider: {provider_name}. "
            f"Supported: qwen, kimi, minimax, local"
        )


@click.group()
def cli() -> None:
    """Albumind — 自然语言照片搜索工具."""
    pass


@cli.command()
@click.argument("source_dir", type=click.Path(exists=True, file_okay=False))
@click.option(
    "--db",
    default=None,
    help="Output SQLite database path (default: ./albumind.db)",
)
@click.option(
    "--provider",
    default=None,
    help="LLM provider name (qwen, kimi, minimax, or local; default: qwen)",
)
@click.option("--model", default=None, help="LLM model name")
@click.option(
    "--batch-size",
    type=int,
    default=None,
    help="Concurrent annotation workers (default: 1, max: 5)",
)
@click.option(
    "--force",
    is_flag=True,
    help="Re-index all photos regardless of existing state",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Scan and show what would be indexed, don't annotate",
)
@click.option(
    "--verbose", "-v", is_flag=True, help="Enable verbose logging"
)
def index(
    source_dir: str,
    db: Optional[str],
    provider: Optional[str],
    model: Optional[str],
    batch_size: Optional[int],
    force: bool,
    dry_run: bool,
    verbose: bool,
) -> None:
    """Index photos in SOURCE_DIR for natural language search."""
    _setup_logging(verbose)
    logger = logging.getLogger(__name__)

    # Load configuration
    config = load_config()
    db_path = db or config.indexing.db_path
    llm_provider = provider or config.llm.default_provider
    llm_model = model or (
        getattr(config.llm.providers.get(llm_provider, {}), "model", None)
    )
    bs = min(batch_size or config.indexing.batch_size, 5)

    click.echo(f"📁 Scanning: {source_dir}")
    click.echo(f"💾 Database: {db_path}")
    click.echo(f"🤖 Provider: {llm_provider}" + (f" ({llm_model})" if llm_model else ""))

    # Scan directory
    try:
        photos = list(scan_directory(source_dir))
    except (FileNotFoundError, NotADirectoryError) as e:
        click.echo(f"❌ Error: {e}", err=True)
        sys.exit(2)

    if not photos:
        click.echo("📭 No supported photo files found.")
        sys.exit(0)

    click.echo(f"📸 Found {len(photos)} photos")

    # Dry-run mode
    if dry_run:
        click.echo("\n── Dry Run ──")
        for i, photo in enumerate(photos, 1):
            exif = extract_exif(photo.file_path)
            taken = exif.taken_at or "unknown"
            gps = ""
            if exif.gps_lat and exif.gps_lng:
                gps = f" [{exif.gps_lat}, {exif.gps_lng}]"
            click.echo(
                f"  {i:>3}. {Path(photo.file_path).name}  "
                f"({photo.file_format}, {_format_size(photo.file_size)})"
                f"  taken: {taken}{gps}"
            )
        click.echo(
            f"\n✅ Dry-run complete: {len(photos)} photos found. "
            f"No database created, no API calls made."
        )
        sys.exit(0)

    # Full indexing mode
    storage = Storage(db_path)
    storage.initialize()

    start_time = time.time()

    # Incremental / resume logic [US3]
    existing_db = Path(db_path).exists() and Path(db_path).stat().st_size > 0
    if existing_db and not force:
        from albumind.scanner import incremental_scan
        new_photos, changed_photos, stale_photos = incremental_scan(
            source_dir, storage
        )

        # Mark stale photos
        for sp in stale_photos:
            if sp.id:
                storage.update_state(sp.id, "stale")
                click.echo(f"    📍 Marked stale: {Path(sp.file_path).name}")

        # Combine new and changed into work queue
        photos = new_photos + changed_photos

        if stale_photos:
            click.echo(f"\n📍 {len(stale_photos)} photos no longer found (marked stale)")

        if not photos:
            click.echo("\n✅ All photos already indexed. Nothing to do.")
            click.echo("   Use --force to re-annotate all photos.")
            storage.close()
            sys.exit(0)

        click.echo(
            f"📸 {len(new_photos)} new + {len(changed_photos)} changed = "
            f"{len(photos)} to process"
        )
    elif existing_db and force:
        # Re-scan all photos
        click.echo("🔁 --force: re-annotating all photos")

    # Create session
    session = IndexingSession(
        source_dir=source_dir,
        db_path=db_path,
        llm_provider=llm_provider,
        llm_model=llm_model,
        batch_size=bs,
        started_at=datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
        total_photos=len(photos),
    )
    session_id = storage.save_session(session)
    session.id = session_id

    click.echo(f"\n📝 Session #{session_id} started")

    # Get annotator
    try:
        annotator = _get_annotator(llm_provider, llm_model)
    except ValueError as e:
        click.echo(f"❌ Configuration error: {e}", err=True)
        sys.exit(2)

    # Process photos
    total = len(photos)
    new_count = 0
    updated_count = 0
    skipped_count = 0
    failed_count = 0

    try:
        if bs > 1 and llm_provider != "local":
            # Parallel processing with ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=bs) as executor:
                futures = {}
                for photo in photos:
                    future = executor.submit(
                        _process_photo, photo, storage, annotator,
                        force, logger
                    )
                    futures[future] = photo

                completed = 0
                for future in as_completed(futures):
                    photo = futures[future]
                    completed += 1
                    try:
                        result = future.result()
                        if result == "new":
                            new_count += 1
                        elif result == "updated":
                            updated_count += 1
                        elif result == "skipped":
                            skipped_count += 1
                        elif result == "failed":
                            failed_count += 1
                    except Exception as e:
                        failed_count += 1
                        logger.error(
                            "Unexpected error processing %s: %s",
                            photo.file_path, e,
                        )

                    # Basic progress
                    click.echo(
                        f"  [{completed}/{total}] "
                        f"{Path(photo.file_path).name} — "
                        f"{result if not isinstance(result, str) else result}"
                    )
        else:
            # Sequential processing
            for i, photo in enumerate(photos, 1):
                click.echo(
                    f"  [{i}/{total}] Processing "
                    f"{Path(photo.file_path).name}..."
                )
                try:
                    result = _process_photo(
                        photo, storage, annotator, force, logger
                    )
                    if result == "new":
                        new_count += 1
                        click.echo("    ✅ Annotated (new)")
                    elif result == "updated":
                        updated_count += 1
                        click.echo("    ✅ Re-annotated (updated)")
                    elif result == "skipped":
                        skipped_count += 1
                        click.echo("    ⏭ Already indexed, skipped")
                    elif result == "failed":
                        failed_count += 1
                        click.echo("    ❌ Annotation failed")
                except AnnotationError as e:
                    failed_count += 1
                    click.echo(f"    ❌ {e}")
                except Exception as e:
                    failed_count += 1
                    click.echo(f"    ❌ Unexpected error: {e}")

    except KeyboardInterrupt:
        click.echo("\n⏸ Interrupted. Progress saved.")
        _finish_session(
            storage, session, start_time,
            new_count, updated_count, skipped_count, failed_count,
        )
        storage.close()
        sys.exit(0)

    # Final summary
    result = _finish_session(
        storage, session, start_time,
        new_count, updated_count, skipped_count, failed_count,
    )
    storage.close()

    succeeded = result.new + result.updated
    click.echo(f"\n{'='*40}")
    click.echo("📊 Indexing Complete")
    click.echo(f"  {'Total:':<12} {result.total}")
    click.echo(f"  {'New:':<12} {result.new}")
    click.echo(f"  {'Updated:':<12} {result.updated}")
    click.echo(f"  {'Succeeded:':<12} {succeeded}")
    click.echo(f"  {'Skipped:':<12} {result.skipped}")
    click.echo(f"  {'Failed:':<12} {result.failed}")
    click.echo(f"  {'Duration:':<12} {result.duration_seconds:.1f}s")

    sys.exit(0 if failed_count == 0 else 1)


def _process_photo(photo, storage, annotator, force, logger):
    """Process a single photo: EXIF → LLM → embedding → storage."""
    # Check if already indexed
    existing = storage.get_photo_by_hash(photo.file_hash)
    if existing and existing.processing_state == "done" and not force:
        return "skipped"

    # Extract EXIF
    exif = extract_exif(photo.file_path)
    photo.taken_at = exif.taken_at
    photo.gps_lat = exif.gps_lat  # NULL when EXIF absent [per spec refinement]
    photo.gps_lng = exif.gps_lng
    photo.camera_model = exif.camera_model

    if existing:
        photo.id = existing.id

    # LLM annotation
    from albumind.annotator import parse_annotation_response
    annotation = annotator.annotate(photo.file_path)

    # Populate annotation fields
    photo.caption_short = annotation.caption_short
    photo.caption_long = annotation.caption_long
    photo.scene = annotation.scene
    photo.tags = annotation.tags
    photo.main_subjects = annotation.main_subjects
    photo.activities = annotation.activities
    photo.style_labels = annotation.style_labels
    photo.quality_flags = annotation.quality_flags
    photo.people_count = annotation.people_count
    photo.llm_provider = annotator.provider_name
    photo.annotation_version = 1
    photo.annotated_at = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

    # CLIP embedding
    from albumind.embedding import generate_embedding
    embedding = generate_embedding(photo.file_path)
    photo.embedding = embedding

    # Mark as done
    photo.processing_state = "done"

    # Save to database
    photo_id = storage.save_photo(photo)
    photo.id = photo_id

    return "updated" if existing else "new"


def _finish_session(
    storage, session, start_time,
    new_count, updated_count, skipped_count, failed_count,
) -> ProcessingResult:
    """Update session and return processing result."""
    duration = time.time() - start_time
    session.completed_at = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    session.processed = new_count + updated_count
    session.failed = failed_count
    session.skipped = skipped_count
    storage.update_session(session)

    return ProcessingResult(
        total=new_count + updated_count + skipped_count + failed_count,
        new=new_count,
        updated=updated_count,
        skipped=skipped_count,
        failed=failed_count,
        duration_seconds=duration,
    )


@cli.command()
@click.argument("source_dir", type=click.Path(exists=True, file_okay=False))
@click.option(
    "--db",
    default=None,
    help="Database path (default: ./albumind.db)",
)
def status(source_dir: str, db: Optional[str]) -> None:
    """Show indexing status for a directory."""
    config = load_config()
    db_path = db or config.indexing.db_path

    if not Path(db_path).exists():
        click.echo(f"❌ No database found at {db_path}")
        click.echo("   Run `albumind index` first to create one.")
        sys.exit(2)

    storage = Storage(db_path)
    storage.initialize()
    stats = storage.get_stats()
    storage.close()

    click.echo(f"\n📊 Indexing Status for: {source_dir}")
    click.echo(f"{'─'*40}")
    click.echo(f"  Total photos:        {stats['total']}")
    click.echo(f"  Indexed:             {stats['indexed']}")
    click.echo(f"  Pending:             {stats['pending']}")
    click.echo(f"  Failed:              {stats['failed']}")
    click.echo(f"  Stale:               {stats['stale']}")
    click.echo(f"  Last indexed:        {stats['last_indexed']}")
    click.echo(f"{'─'*40}")


def _format_size(size_bytes: Optional[int]) -> str:
    """Format file size in human-readable form."""
    if size_bytes is None:
        return "unknown"
    for unit in ("B", "KB", "MB", "GB"):
        if size_bytes < 1024:
            return f"{size_bytes:.0f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} TB"


@cli.command()
@click.argument("query", nargs=-1, required=True)
@click.option(
    "--db",
    default=None,
    help="SQLite database path (default: ./albumind.db)",
)
@click.option(
    "--limit",
    type=int,
    default=50,
    help="Maximum results to return (default: 50)",
)
@click.option(
    "--threshold",
    type=int,
    default=3,
    help="Minimum text matches to skip vector search (default: 3)",
)
@click.option(
    "--vector",
    is_flag=True,
    help="Force vector search",
)
@click.option(
    "--llm",
    is_flag=True,
    help="Force LLM-assisted search (after 2 unsatisfactory searches)",
)
@click.option(
    "--verbose", "-v", is_flag=True, help="Enable verbose logging"
)
def search(
    query: tuple[str],
    db: Optional[str],
    limit: int,
    threshold: int,
    vector: bool,
    llm: bool,
    verbose: bool,
) -> None:
    """Search indexed photos using natural language.

    Examples:

        albumind search "beach sunset"

        albumind search --db ~/photos/albumind.db "birthday party"

        albumind search --limit 10 "mountain hiking"
    """
    _setup_logging(verbose)
    from albumind.search import SearchEngine

    config = load_config()
    db_path = db or config.indexing.db_path
    query_str = " ".join(query)

    if not Path(db_path).exists():
        click.echo(
            f"❌ 数据库文件 \"{db_path}\" 不存在。",
            err=True,
        )
        click.echo("   请先运行 `albumind index` 创建索引数据库。")
        sys.exit(2)

    engine = SearchEngine(db_path)

    # Show CLIP warning if not available and vector/llm requested
    if (vector or llm) and not engine.clip_available:
        click.echo(
            "⚠️  警告: CLIP 模型未安装，仅支持文本搜索。",
            err=True,
        )
        click.echo(
            "   安装方法: pip install open-clip-torch torch",
            err=True,
        )
        if vector:
            vector = False

    results = engine.search(
        query=query_str,
        limit=limit,
        threshold=threshold,
        force_vector=vector,
        force_llm=llm,
    )

    # Display results
    search_type_label = {
        "text": "文本搜索",
        "vector": "语义搜索",
        "hybrid": "混合搜索",
    }.get(results.search_type, results.search_type)

    click.echo(
        f"\n搜索结果 \"{query_str}\""
        f" (找到 {results.total_count} 张照片, "
        f"{results.duration_ms:.0f}ms, "
        f"{search_type_label})"
    )

    if not results.results:
        click.echo("未找到匹配的照片。")
        click.echo("建议尝试其他关键词")
        if engine.clip_available:
            click.echo("或使用 --vector 启用语义搜索。")
        click.echo()
        engine.close()
        sys.exit(0)

    # Tabular results display
    header_top = (
        "───┬──────────────────────┬──────────────────────────┬"
        "──────────┬──────────┬──────"
    )
    click.echo(header_top)
    header_cols = (
        " # │ 文件名              │ 描述                     │"
        " 场景     │ 标签     │ 匹配度"
    )
    click.echo(header_cols)
    header_sep = (
        "───┼──────────────────────┼──────────────────────────┼"
        "──────────┼──────────┼──────"
    )
    click.echo(header_sep)

    for r in results.results:
        score_pct = min(100, int(r.score * 100))
        tags_str = ", ".join(r.tags[:3])
        if len(r.tags) > 3:
            tags_str += "..."
        name = r.file_name
        if len(name) > 20:
            name = name[:17] + "..."
        caption = r.caption_short
        if len(caption) > 24:
            caption = caption[:21] + "..."
        scene = r.scene[:8] if r.scene else ""

        click.echo(
            f" {r.rank:>2}│ {name:<20}│ {caption:<24}│"
            f" {scene:<8}│ {tags_str:<8}│ {score_pct:>3}%"
        )

    footer = (
        "───┴──────────────────────┴──────────────────────────┴"
        "──────────┴──────────┴──────"
    )
    click.echo(footer)

    # Interactive: open photo by number
    click.echo()
    while True:
        choice = click.prompt(
            "输入照片编号打开 (0 = 退出)",
            type=int,
            default=0,
            show_default=False,
        )
        if choice == 0:
            break
        if 1 <= choice <= len(results.results):
            selected = results.results[choice - 1]
            if engine.open_photo(selected.file_path):
                click.echo(f"已打开: {selected.file_name}")
            else:
                click.echo(
                    f"❌ 无法打开文件: {selected.file_name}"
                )
        else:
            click.echo(
                f"无效编号，请输入 1-{len(results.results)} 或 0 退出"
            )

    engine.close()
    sys.exit(0)


if __name__ == "__main__":
    cli()
