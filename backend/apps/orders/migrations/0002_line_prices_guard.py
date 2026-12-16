"""Prices and quantities on a placed order line can never change, even through a direct database update."""

from django.db import migrations

SQL = """
CREATE OR REPLACE FUNCTION orders_line_guard() RETURNS trigger AS $$
BEGIN
    IF NEW.quantity IS DISTINCT FROM OLD.quantity
       OR NEW.unit_supplier_price IS DISTINCT FROM OLD.unit_supplier_price
       OR NEW.unit_retail_price IS DISTINCT FROM OLD.unit_retail_price
       OR NEW.unit_markup IS DISTINCT FROM OLD.unit_markup
       OR NEW.line_total IS DISTINCT FROM OLD.line_total
       OR NEW.seller_payable IS DISTINCT FROM OLD.seller_payable
       OR NEW.markup_total IS DISTINCT FROM OLD.markup_total
       OR NEW.currency IS DISTINCT FROM OLD.currency THEN
        RAISE EXCEPTION 'Prices and quantities on a placed order never change.';
    END IF;
    RETURN NEW;
END
$$ LANGUAGE plpgsql;

CREATE TRIGGER orders_line_prices_fixed
    BEFORE UPDATE ON orders_orderline
    FOR EACH ROW EXECUTE FUNCTION orders_line_guard();
"""

REVERSE = """
DROP TRIGGER IF EXISTS orders_line_prices_fixed ON orders_orderline;
DROP FUNCTION IF EXISTS orders_line_guard();
"""


class Migration(migrations.Migration):
    dependencies = [("orders", "0001_initial")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
