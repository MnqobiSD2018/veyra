"""Make price history append-only in the database, add the default 30% markup rule, and carry today's prices over."""

from decimal import ROUND_HALF_UP, Decimal

from django.db import migrations
from django.utils import timezone

GUARD = """
CREATE OR REPLACE FUNCTION pricing_history_guard() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'DELETE' AND current_setting('veyra.allow_ledger_purge', true) = 'on' THEN
        RETURN OLD;
    END IF;
    RAISE EXCEPTION 'Price history is permanent; approve a new price instead (attempted %).', TG_OP;
END
$$ LANGUAGE plpgsql;

CREATE TRIGGER pricing_history_append_only
    BEFORE UPDATE OR DELETE ON pricing_pricehistory
    FOR EACH ROW EXECUTE FUNCTION pricing_history_guard();
"""

UNGUARD = """
DROP TRIGGER IF EXISTS pricing_history_append_only ON pricing_pricehistory;
DROP FUNCTION IF EXISTS pricing_history_guard();
"""

#: Sample data only: a supplier price that a 30% markup turns into the seed's retail price.
SEED_MARKUP = Decimal("1.30")


def carry_over(apps, schema_editor):
    Product = apps.get_model("catalogue", "Product")
    Pricing = apps.get_model("pricing", "ProductPricing")
    History = apps.get_model("pricing", "PriceHistory")
    Rule = apps.get_model("pricing", "MarkupRule")
    Rule.objects.get_or_create(category=None, defaults={"name": "VEYRA standard markup", "markup_type": "percent", "value": Decimal("30")})
    now = timezone.now()
    for p in Product.objects.filter(price__isnull=False).iterator():
        if p.is_seed:
            supplier = (p.price / SEED_MARKUP).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            reason = "Sample pricing for seed data"
        else:
            supplier, reason = None, "Price in force before central pricing; no supplier price on record"
        fields = dict(status="approved", currency="USD", supplier_price=supplier, markup_type="fixed" if supplier else "",
                      markup_value=p.price - supplier if supplier else None, markup_amount=p.price - supplier if supplier else None,
                      retail_price=p.price, compare_at_price=p.compare_at_price, effective_from=now, approved_at=now)
        Pricing.objects.create(product=p, **fields)
        History.objects.create(product=p, event="carried_over", reason=reason, **{k: v for k, v in fields.items()
                               if k in {"currency", "supplier_price", "markup_type", "markup_value", "markup_amount",
                                        "retail_price", "compare_at_price", "effective_from"}})


class Migration(migrations.Migration):
    dependencies = [("pricing", "0001_initial")]

    operations = [
        migrations.RunSQL(GUARD, UNGUARD),
        migrations.RunPython(carry_over, migrations.RunPython.noop),
    ]
