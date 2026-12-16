"""Database guards: ledger entries can't be changed or deleted, and every ledger transaction must balance when it commits."""

from django.db import migrations

SQL = """
CREATE OR REPLACE FUNCTION ledger_entry_guard() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'Ledger entries are permanent; post a reversing transaction instead (attempted %).', TG_OP;
END
$$ LANGUAGE plpgsql;

CREATE TRIGGER ledger_entry_append_only
    BEFORE UPDATE OR DELETE ON ledger_ledgerentry
    FOR EACH ROW EXECUTE FUNCTION ledger_entry_guard();

CREATE OR REPLACE FUNCTION ledger_transaction_balanced() RETURNS trigger AS $$
DECLARE
    d numeric; c numeric;
BEGIN
    SELECT COALESCE(SUM(debit), 0), COALESCE(SUM(credit), 0) INTO d, c
      FROM ledger_ledgerentry WHERE transaction_id = NEW.transaction_id;
    IF d <> c THEN
        RAISE EXCEPTION 'Ledger transaction % does not balance: debits %, credits %.', NEW.transaction_id, d, c;
    END IF;
    RETURN NULL;
END
$$ LANGUAGE plpgsql;

-- Checked at COMMIT, after every entry of the transaction is in.
CREATE CONSTRAINT TRIGGER ledger_entries_balance
    AFTER INSERT ON ledger_ledgerentry
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION ledger_transaction_balanced();

CREATE OR REPLACE FUNCTION ledger_transaction_guard() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'Ledger transactions are permanent (attempted %).', TG_OP;
END
$$ LANGUAGE plpgsql;

CREATE TRIGGER ledger_transaction_append_only
    BEFORE UPDATE OR DELETE ON ledger_ledgertransaction
    FOR EACH ROW EXECUTE FUNCTION ledger_transaction_guard();
"""

REVERSE = """
DROP TRIGGER IF EXISTS ledger_entry_append_only ON ledger_ledgerentry;
DROP TRIGGER IF EXISTS ledger_entries_balance ON ledger_ledgerentry;
DROP TRIGGER IF EXISTS ledger_transaction_append_only ON ledger_ledgertransaction;
DROP FUNCTION IF EXISTS ledger_entry_guard();
DROP FUNCTION IF EXISTS ledger_transaction_balanced();
DROP FUNCTION IF EXISTS ledger_transaction_guard();
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0002_initial")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
