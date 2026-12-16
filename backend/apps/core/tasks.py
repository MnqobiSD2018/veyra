"""
A small background task queue kept in PostgreSQL. No extra service to run: a worker (`manage.py run_tasks`) takes
queued tasks one at a time with SKIP LOCKED, so several workers can run side by side without taking the same task.

    @task("imaging.process")
    def process(photo_id): ...

    enqueue("imaging.process", photo_id=photo.pk)   # runs after the current transaction commits

With TASKS_RUN_INLINE (development and tests) the task runs in the same process straight after the commit, so nothing
else needs starting. A task that raises is retried with a growing delay, then marked failed and its `on_failure`
handler (if any) is called, so the thing it was working on never stays "processing" for ever.
"""

import logging
import traceback
from datetime import timedelta
from typing import Callable

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import Task

log = logging.getLogger("veyra.tasks")

_REGISTRY: dict[str, Callable] = {}
_ON_FAILURE: dict[str, Callable] = {}
#: Tasks running longer than this are assumed to belong to a worker that died, and are queued again.
STALE_AFTER = timedelta(minutes=15)


def task(name: str, *, on_failure: Callable | None = None):
    def register(fn):
        _REGISTRY[name] = fn
        if on_failure:
            _ON_FAILURE[name] = on_failure
        return fn
    return register


def enqueue(name: str, *, max_attempts: int = 3, run_after=None, **payload) -> Task:
    """Queue a task. With `run_after` it waits until then (a worker picks it up; inline mode never runs it early)."""
    if name not in _REGISTRY:
        raise KeyError(f"No task called {name}.")
    now = timezone.now()
    t = Task.objects.create(name=name, payload=payload, max_attempts=max_attempts, run_after=max(run_after or now, now))
    if getattr(settings, "TASKS_RUN_INLINE", False) and t.run_after <= now:
        transaction.on_commit(lambda: run_task(t.pk))
    return t


def _claim(pk: int | None = None) -> Task | None:
    with transaction.atomic():
        qs = Task.objects.select_for_update(skip_locked=True).filter(status=Task.Status.QUEUED, run_after__lte=timezone.now())
        t = (qs.filter(pk=pk) if pk else qs.order_by("run_after", "id")).first()
        if t is None:
            return None
        t.status, t.attempts, t.started_at = Task.Status.RUNNING, t.attempts + 1, timezone.now()
        t.save(update_fields=["status", "attempts", "started_at"])
        return t


def _execute(t: Task) -> None:
    try:
        _REGISTRY[t.name](**t.payload)
    except Exception as exc:  # noqa: BLE001 - every failure is recorded on the task
        t.last_error = "".join(traceback.format_exception_only(exc)).strip()[:2000]
        log.warning("task %s #%s failed (attempt %s): %s", t.name, t.pk, t.attempts, t.last_error)
        if t.attempts >= t.max_attempts:
            t.status, t.finished_at = Task.Status.FAILED, timezone.now()
            t.save(update_fields=["status", "finished_at", "last_error"])
            if t.name in _ON_FAILURE:
                try:
                    _ON_FAILURE[t.name](error=t.last_error, **t.payload)
                except Exception:  # noqa: BLE001
                    log.exception("on_failure for task %s #%s failed", t.name, t.pk)
        else:
            t.status, t.run_after = Task.Status.QUEUED, timezone.now() + timedelta(seconds=30 * 2 ** (t.attempts - 1))
            t.save(update_fields=["status", "run_after", "last_error"])
            if getattr(settings, "TASKS_RUN_INLINE", False):
                # No worker in this mode: try again straight away rather than leaving it queued.
                t.run_after = timezone.now()
                t.save(update_fields=["run_after"])
                run_task(t.pk)
        return
    t.status, t.finished_at, t.last_error = Task.Status.DONE, timezone.now(), ""
    t.save(update_fields=["status", "finished_at", "last_error"])


def run_task(pk: int) -> bool:
    t = _claim(pk)
    if t is None:
        return False
    _execute(t)
    return True


def run_next() -> bool:
    """Run the oldest due task. False when there was nothing to do."""
    t = _claim()
    if t is None:
        return False
    _execute(t)
    return True


def requeue_stale() -> int:
    return Task.objects.filter(status=Task.Status.RUNNING, started_at__lt=timezone.now() - STALE_AFTER).update(
        status=Task.Status.QUEUED, run_after=timezone.now())
