"""The delivery options the storefront offered before Step 7, now as staff-editable settings."""

from decimal import Decimal

from django.db import migrations

CITIES = ["Harare", "Bulawayo", "Chitungwiza", "Mutare", "Gweru", "Kwekwe", "Kadoma", "Masvingo", "Chinhoyi", "Marondera",
          "Bindura", "Victoria Falls", "Kariba", "Hwange", "Beitbridge"]


def create(apps, schema_editor):
    Zone = apps.get_model("shipping", "DeliveryZone")
    Method = apps.get_model("shipping", "DeliveryMethod")
    nationwide = Zone.objects.create(name="Zimbabwe", cities=CITIES, position=0)
    harare = Zone.objects.create(name="Harare metro", cities=["Harare", "Chitungwiza"], position=1)
    Method.objects.create(code="standard", name="Nationwide courier", detail="2 to 4 working days, anywhere in Zimbabwe",
                          fee=Decimal("8.00"), free_from=Decimal("150.00"), min_days=2, max_days=4, position=0)
    Method.objects.create(code="express", name="Harare next day", detail="Order before 2 pm, Harare and Chitungwiza only",
                          zone=harare, fee=Decimal("5.00"), min_days=1, max_days=1, position=1)
    Method.objects.create(code="collect", name="Collection point", detail="We message you when it is ready to collect",
                          kind="collection", fee=Decimal("0.00"), min_days=2, max_days=3, position=2)
    assert nationwide


class Migration(migrations.Migration):
    dependencies = [("shipping", "0001_initial")]
    operations = [migrations.RunPython(create, migrations.RunPython.noop)]
