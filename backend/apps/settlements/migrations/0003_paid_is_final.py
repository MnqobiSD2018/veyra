"""Once money has gone out, its record is final: a paid payout, a paid settlement and a paid refund can't be changed or
deleted. Corrections are new records (a recovery settlement, a reversing ledger entry)."""

from django.db import migrations

SQL = """
CREATE OR REPLACE FUNCTION paid_record_guard() RETURNS trigger AS $$
BEGIN
    IF OLD.status = 'paid' THEN
        RAISE EXCEPTION '% % is paid and can''t be changed (attempted %). Record a correction instead.', TG_TABLE_NAME, OLD.id, TG_OP;
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END
$$ LANGUAGE plpgsql;

CREATE TRIGGER payout_paid_is_final BEFORE UPDATE OR DELETE ON settlements_payout
    FOR EACH ROW EXECUTE FUNCTION paid_record_guard();
CREATE TRIGGER settlement_paid_is_final BEFORE UPDATE OR DELETE ON settlements_settlement
    FOR EACH ROW EXECUTE FUNCTION paid_record_guard();
CREATE TRIGGER refund_paid_is_final BEFORE UPDATE OR DELETE ON payments_refund
    FOR EACH ROW EXECUTE FUNCTION paid_record_guard();
"""

REVERSE = """
DROP TRIGGER IF EXISTS payout_paid_is_final ON settlements_payout;
DROP TRIGGER IF EXISTS settlement_paid_is_final ON settlements_settlement;
DROP TRIGGER IF EXISTS refund_paid_is_final ON payments_refund;
DROP FUNCTION IF EXISTS paid_record_guard();
"""


class Migration(migrations.Migration):
    dependencies = [("settlements", "0002_backfill"), ("payments", "0002_refund")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
