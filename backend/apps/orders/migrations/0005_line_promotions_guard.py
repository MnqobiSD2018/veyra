"""The promotional amounts on a placed order line (its regular price, discount and who paid it) can never change either."""

from django.db import migrations

COLUMNS = ["quantity", "unit_supplier_price", "unit_retail_price", "unit_markup", "line_total", "seller_payable", "markup_total",
           "currency"]
NEW = ["unit_regular_price", "offer_kind", "deal_id", "discount_total", "seller_funded", "veyra_funded", "coupon_discount"]


def guard(columns):
    checks = "\n       OR ".join(f"NEW.{c} IS DISTINCT FROM OLD.{c}" for c in columns)
    return f"""
CREATE OR REPLACE FUNCTION orders_line_guard() RETURNS trigger AS $$
BEGIN
    IF {checks} THEN
        RAISE EXCEPTION 'Prices and quantities on a placed order never change.';
    END IF;
    RETURN NEW;
END
$$ LANGUAGE plpgsql;
"""


class Migration(migrations.Migration):
    dependencies = [("orders", "0004_promotions")]
    operations = [migrations.RunSQL(guard(COLUMNS + NEW), guard(COLUMNS))]
