from django.core.management.base import BaseCommand

from apps.pricing.services import apply_scheduled


class Command(BaseCommand):
    help = "Put approved prices with a future start date in force once that date arrives. Run every few minutes."

    def handle(self, *args, **options):
        self.stdout.write(f"Put {apply_scheduled()} scheduled price(s) in force.")
