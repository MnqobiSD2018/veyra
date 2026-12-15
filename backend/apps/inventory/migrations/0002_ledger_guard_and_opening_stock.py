"""Make the stock ledger append-only in the database, and move each variant's old stock number into the ledger."""

from django.db import migrations

GUARD = """
CREATE OR REPLACE FUNCTION inventory_ledger_guard() RETURNS trigger AS $$
BEGIN
    -- Only the seed-data remover may delete history, and it must say so for its own transaction.
    IF TG_OP = 'DELETE' AND current_setting('veyra.allow_ledger_purge', true) = 'on' THEN
        RETURN OLD;
    END IF;
    RAISE EXCEPTION 'Stock movements are permanent; record a correcting movement instead (attempted %).', TG_OP;
END
$$ LANGUAGE plpgsql;

CREATE TRIGGER inventory_ledger_append_only
    BEFORE UPDATE OR DELETE ON inventory_inventorymovement
    FOR EACH ROW EXECUTE FUNCTION inventory_ledger_guard();
"""

UNGUARD = """
DROP TRIGGER IF EXISTS inventory_ledger_append_only ON inventory_inventorymovement;
DROP FUNCTION IF EXISTS inventory_ledger_guard();
"""


def opening_stock(apps, schema_editor):
    """Each variant's stock becomes an 'initial stock' line at its owner's default location."""
    Variant = apps.get_model("catalogue", "ProductVariant")
    Location = apps.get_model("inventory", "InventoryLocation")
    Record = apps.get_model("inventory", "InventoryRecord")
    Movement = apps.get_model("inventory", "InventoryMovement")
    locations = {}
    for v in Variant.objects.select_related("product").iterator():
        owner = v.product.seller_id
        if owner not in locations:
            locations[owner] = (Location.objects.filter(owner_id=owner, is_default=True).first()
                                or Location.objects.create(owner_id=owner, is_default=True, name="VEYRA warehouse" if owner is None else "Main store"))
        loc = locations[owner]
        record = Record.objects.create(variant=v, location=loc, on_hand=v.stock)
        if v.stock:
            Movement.objects.create(record=record, product_id=v.product_id, variant=v, seller_id=owner, location=loc,
                                    movement_type="initial", bucket="on_hand", quantity_change=v.stock,
                                    previous_quantity=0, new_quantity=v.stock, reason="Opening stock carried over from the catalogue")


class Migration(migrations.Migration):
    dependencies = [("inventory", "0001_initial"), ("catalogue", "0001_initial")]

    operations = [
        migrations.RunSQL(GUARD, UNGUARD),
        migrations.RunPython(opening_stock, migrations.RunPython.noop),
    ]
