"""
Source health checks — lightweight diagnostics for installed sources.
Runs search → details → chapters → pages and reports per-step results.
"""
import logging
import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Optional

logger = logging.getLogger("health_check")


class HealthStatus(Enum):
    UNKNOWN = "unknown"
    WORKING = "working"
    DEGRADED = "degraded"
    BROKEN = "broken"


@dataclass
class StepResult:
    name: str
    success: bool
    error: Optional[str] = None
    latency_ms: int = 0


@dataclass
class SourceHealth:
    source_id: str
    name: str
    status: HealthStatus = HealthStatus.UNKNOWN
    steps: list[StepResult] = field(default_factory=list)
    last_checked: float = 0
    error_summary: str = ""

    def to_dict(self) -> dict:
        return {
            "source_id": self.source_id,
            "name": self.name,
            "status": self.status.value,
            "steps": [{"name": s.name, "success": s.success, "error": s.error, "latency_ms": s.latency_ms} for s in self.steps],
            "last_checked": self.last_checked,
            "error_summary": self.error_summary,
        }


class HealthChecker:
    """
    Runs health checks on sources. Checks are:
    1. search("test") - returns at least one result
    2. get_manga_details(first_result)
    3. get_chapters(details)
    4. get_pages(first_chapter) if chapters exist
    """

    def __init__(self, on_complete: Optional[Callable[[SourceHealth], None]] = None):
        self._on_complete = on_complete
        self._running = False
        self._cancel = False

    def check_source(self, extension) -> SourceHealth:
        """Run full health check synchronously. Returns SourceHealth."""
        health = SourceHealth(source_id=extension.info.id, name=extension.name)
        import time
        health.last_checked = time.time()

        # Step 1: Search
        step = self._run_step("search", lambda: extension.get_popular(1))
        health.steps.append(step)
        if not step.success:
            health.status = HealthStatus.BROKEN
            health.error_summary = f"Search failed: {step.error}"
            return health

        results = step.error  # actually the result when success
        if not results or not results[0]:
            health.status = HealthStatus.BROKEN
            health.error_summary = "Search returned no results"
            return health

        manga_item = results[0]

        # Step 2: Details
        step = self._run_step("details", lambda: extension.get_manga_details(manga_item))
        health.steps.append(step)
        if not step.success:
            health.status = HealthStatus.BROKEN
            health.error_summary = f"Details failed: {step.error}"
            return health

        manga_details = step.error

        # Step 3: Chapters
        step = self._run_step("chapters", lambda: extension.get_chapters(manga_details))
        health.steps.append(step)
        if not step.success:
            health.status = HealthStatus.DEGRADED
            health.error_summary = f"Chapters failed: {step.error}"
            return health

        chapters = step.error
        if not chapters:
            health.status = HealthStatus.DEGRADED
            health.error_summary = "No chapters returned"
            return health

        # Step 4: Pages (only if chapters exist)
        step = self._run_step("pages", lambda: extension.get_pages(chapters[0]))
        health.steps.append(step)
        if not step.success:
            health.status = HealthStatus.DEGRADED
            health.error_summary = f"Pages failed: {step.error}"
            return health

        # All passed
        health.status = HealthStatus.WORKING
        health.error_summary = ""
        return health

    def _run_step(self, name: str, fn) -> StepResult:
        import time
        start = time.time()
        try:
            result = fn()
            latency = int((time.time() - start) * 1000)
            return StepResult(name=name, success=True, error=result, latency_ms=latency)
        except Exception as e:
            latency = int((time.time() - start) * 1000)
            return StepResult(name=name, success=False, error=str(e), latency_ms=latency)

    def check_async(self, extension):
        """Run check in background thread."""
        if self._running:
            return
        self._running = True
        self._cancel = False

        def work():
            try:
                health = self.check_source(extension)
                if self._on_complete and not self._cancel:
                    # Run callback on main thread
                    from gi.repository import GLib
                    GLib.idle_add(self._on_complete, health)
            finally:
                self._running = False

        threading.Thread(target=work, daemon=True).start()

    def cancel(self):
        self._cancel = True


# Module-level cache
_health_cache: dict[str, SourceHealth] = {}


def get_cached_health(source_id: str) -> Optional[SourceHealth]:
    return _health_cache.get(source_id)


def set_cached_health(health: SourceHealth):
    _health_cache[health.source_id] = health


def clear_cache():
    _health_cache.clear()