"""A recorded sale line can never be changed or deleted, even directly in the database."""

from django.db import migrations

SQL = """
CREATE OR REPLACE FUNCTION pos_line_guard() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'Recorded sale lines are permanent; reverse the sale instead (attempted %).', TG_OP;
END
$$ LANGUAGE plpgsql;

CREATE TRIGGER pos_line_permanent
    BEFORE UPDATE OR DELETE ON pos_saleline
    FOR EACH ROW EXECUTE FUNCTION pos_line_guard();
"""

REVERSE = """
DROP TRIGGER IF EXISTS pos_line_permanent ON pos_saleline;
DROP FUNCTION IF EXISTS pos_line_guard();
"""


class Migration(migrations.Migration):
    dependencies = [("pos", "0002_payment_methods")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
