from django.core.management.base import BaseCommand

from apps.inventory.services import release_expired


class Command(BaseCommand):
    help = "Put stock held by unpaid online orders back on sale once their time is up. Run every few minutes."

    def handle(self, *args, **options):
        n = release_expired()
        self.stdout.write(f"Released {n} expired reservation(s).")
