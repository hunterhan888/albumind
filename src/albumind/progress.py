"""Progress display utilities for the indexing pipeline.

Provides real-time progress bar with ETA and structured logging,
building on the basic progress output from main.py.
"""

import logging
import math
import time
from typing import Optional

logger = logging.getLogger(__name__)


class ProgressTracker:
    """Tracks and displays indexing progress with ETA.

    Usage:
        tracker = ProgressTracker(total=100)
        for i in range(100):
            # ... do work ...
            tracker.update(processed=i+1)
    """

    def __init__(
        self,
        total: int,
        bar_width: int = 40,
    ):
        self.total = total
        self.bar_width = bar_width
        self.start_time = time.time()
        self._last_update = 0.0
        self._min_interval = 0.5  # Don't refresh more than twice/second

    def _format_time(self, seconds: float) -> str:
        """Format seconds into human-readable time."""
        if seconds < 60:
            return f"{seconds:.0f}s"
        elif seconds < 3600:
            return f"{math.floor(seconds / 60)}m {seconds % 60:.0f}s"
        else:
            return (
                f"{math.floor(seconds / 3600)}h "
                f"{math.floor((seconds % 3600) / 60)}m"
            )

    def render(
        self,
        processed: int,
        failed: int = 0,
        skipped: int = 0,
        current_file: Optional[str] = None,
    ) -> str:
        """Render a progress bar string.

        Args:
            processed: Number of photos processed so far.
            failed: Number of failed annotations.
            skipped: Number of skipped photos.
            current_file: Currently processing file (for display).

        Returns:
            Formatted progress string (single line).
        """
        elapsed = time.time() - self.start_time
        done = processed + failed + skipped
        pct = done / max(self.total, 1)

        # Calculate ETA
        if done > 0:
            rate = done / elapsed
            remaining_items = max(self.total - done, 0)
            eta = remaining_items / rate if rate > 0 else 0
            eta_str = self._format_time(eta)
        else:
            eta_str = "?"

        # Build progress bar
        filled = int(self.bar_width * pct)
        bar = "█" * filled + "░" * (self.bar_width - filled)

        elapsed_str = self._format_time(elapsed)

        parts = [
            f"\r[{bar}]",
            f" {done}/{self.total}",
            f" {pct:.0%}",
            f" | processed:{processed}",
            f" failed:{failed}",
            f" skipped:{skipped}",
            f" | {elapsed_str} elapsed",
            f" ETA {eta_str}",
        ]
        if current_file:
            # Truncate filename for display
            name = current_file.rsplit("/", 1)[-1]
            if len(name) > 30:
                name = "..." + name[-27:]
            parts.append(f" | {name}")

        return "".join(parts)

    def update(
        self,
        processed: int,
        failed: int = 0,
        skipped: int = 0,
        current_file: Optional[str] = None,
    ) -> None:
        """Update and display progress.

        Throttles to avoid too frequent updates.
        """
        now = time.time()
        if now - self._last_update < self._min_interval:
            return
        self._last_update = now

        line = self.render(processed, failed, skipped, current_file)
        print(line, end="", flush=True)

    def finish(
        self,
        processed: int,
        failed: int = 0,
        skipped: int = 0,
    ) -> str:
        """Display final progress line and return summary.

        Returns:
            Summary line string.
        """
        elapsed = time.time() - self.start_time
        line = self.render(processed, failed, skipped)
        print(line)  # Newline after final progress
        print()
        return (
            f"Completed: {processed} processed, {failed} failed, "
            f"{skipped} skipped in {self._format_time(elapsed)}"
        )
