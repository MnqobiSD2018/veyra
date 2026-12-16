from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.cart.models import Cart
from apps.wishlist.models import WishlistItem


class Command(BaseCommand):
    help = "Delete guest bags and guest wishlists nobody has touched for a while (default 30 days). Customers' own are kept."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=30)

    def handle(self, *args, days, **options):
        cutoff = timezone.now() - timedelta(days=days)
        bags, _ = Cart.objects.filter(user__isnull=True, updated_at__lt=cutoff).delete()
        saved, _ = WishlistItem.objects.filter(user__isnull=True, added_at__lt=cutoff).delete()
        self.stdout.write(f"Deleted {bags} guest bag record(s) and {saved} guest wishlist item(s).")
