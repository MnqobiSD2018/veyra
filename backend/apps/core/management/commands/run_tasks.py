"""Run background tasks: `manage.py run_tasks` keeps working; `--once` empties the queue and stops (for cron)."""

import time

from django.core.management.base import BaseCommand

from apps.core import tasks


class Command(BaseCommand):
    help = "Run queued background tasks (image processing and other slow work)."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Run everything that is due, then stop.")
        parser.add_argument("--sleep", type=float, default=2.0, help="Seconds to wait when the queue is empty.")

    def handle(self, *args, once=False, sleep=2.0, **options):
        _load_tasks()
        done = 0
        while True:
            tasks.requeue_stale()
            while tasks.run_next():
                done += 1
            if once:
                self.stdout.write(f"Ran {done} task(s).")
                return
            time.sleep(sleep)


def _load_tasks():
    """Import every app's tasks module so their tasks are registered."""
    from importlib import import_module

    from django.apps import apps
    for app in apps.get_app_configs():
        try:
            import_module(f"{app.name}.tasks")
        except ModuleNotFoundError as exc:
            if exc.name != f"{app.name}.tasks":
                raise
