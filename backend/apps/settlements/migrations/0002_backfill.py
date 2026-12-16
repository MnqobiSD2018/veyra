"""Orders placed before settlements existed: give each seller's part a settlement, and bring old shipment statuses
into the new flow (accepting used to imply the stock was there)."""

from django.db import migrations
from django.db.models import F


def forwards(apps, schema_editor):
    SellerOrder = apps.get_model("orders", "SellerOrder")
    Settlement = apps.get_model("settlements", "Settlement")
    SellerOrder.objects.filter(accepted_at__isnull=False, stock_confirmed_at__isnull=True).update(stock_confirmed_at=F("accepted_at"))
    SellerOrder.objects.filter(status="awaiting_acceptance", stock_confirmed_at__isnull=True).update(status="awaiting_stock")
    status_for = {"awaiting_payment": "awaiting_payment", "cancelled": "cancelled", "expired": "cancelled",
                  "paid": "awaiting_stock", "needs_attention": "payment_pending"}
    for sub in SellerOrder.objects.filter(seller__isnull=False).select_related("order"):
        if not Settlement.objects.filter(suborder=sub, kind="payable").exists():
            Settlement.objects.create(suborder=sub, seller_id=sub.seller_id, amount=sub.seller_payable,
                                      status=status_for.get(sub.order.status, "awaiting_payment"))


class Migration(migrations.Migration):
    dependencies = [("settlements", "0001_initial"), ("orders", "0003_sellerorder_delivery_note_sellerorder_ready_at_and_more")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
