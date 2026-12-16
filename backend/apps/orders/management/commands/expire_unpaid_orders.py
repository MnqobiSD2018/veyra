from django.core.management.base import BaseCommand

from apps.orders.services import expire_overdue


class Command(BaseCommand):
    help = "Expire orders not paid within their payment window and put their stock back on sale. Run every few minutes."

    def handle(self, *args, **options):
        self.stdout.write(f"Expired {expire_overdue()} unpaid order(s).")
