import django.contrib.postgres.fields
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

GUARD = """
CREATE OR REPLACE FUNCTION audit_entry_guard() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Audit entries are never deleted.';
    END IF;
    IF (to_jsonb(NEW) - 'actor_id') IS DISTINCT FROM (to_jsonb(OLD) - 'actor_id')
       OR (NEW.actor_id IS NOT NULL AND NEW.actor_id IS DISTINCT FROM OLD.actor_id) THEN
        RAISE EXCEPTION 'Audit entries are never changed.';
    END IF;
    RETURN NEW;
END
$$ LANGUAGE plpgsql;

CREATE TRIGGER audit_entry_append_only
    BEFORE UPDATE OR DELETE ON audit_auditentry
    FOR EACH ROW EXECUTE FUNCTION audit_entry_guard();
"""
UNGUARD = """
DROP TRIGGER IF EXISTS audit_entry_append_only ON audit_auditentry;
DROP FUNCTION IF EXISTS audit_entry_guard();
"""


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]

    operations = [
        migrations.CreateModel(
            name="AuditEntry",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("category", models.CharField(choices=[("change", "Staff change"), ("access", "Sensitive record opened"), ("security", "Sign-in and security")], db_index=True, max_length=10)),
                ("actor_email", models.CharField(blank=True, max_length=254)),
                ("actor_roles", django.contrib.postgres.fields.ArrayField(base_field=models.CharField(max_length=32), blank=True, default=list, size=None)),
                ("action", models.CharField(db_index=True, help_text="e.g. seller.approve, staff.roles, auth.login_failed", max_length=80)),
                ("area", models.CharField(db_index=True, max_length=40)),
                ("summary", models.CharField(max_length=300)),
                ("target_type", models.CharField(blank=True, max_length=40)),
                ("target_id", models.CharField(blank=True, db_index=True, max_length=60)),
                ("method", models.CharField(blank=True, max_length=8)),
                ("path", models.CharField(blank=True, max_length=300)),
                ("status_code", models.PositiveSmallIntegerField(blank=True, null=True)),
                ("data", models.JSONField(blank=True, default=dict, help_text="What was sent, with secrets removed.")),
                ("ip", models.GenericIPAddressField(blank=True, null=True)),
                ("user_agent", models.CharField(blank=True, max_length=200)),
                ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL)),
            ],
            options={"verbose_name_plural": "audit entries", "ordering": ["-created_at", "-id"],
                     "indexes": [models.Index(fields=["target_type", "target_id"], name="audit_audit_target__e2abcf_idx")]},
        ),
        migrations.RunSQL(GUARD, UNGUARD),
    ]
