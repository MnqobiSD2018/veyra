from django.db import migrations

METHODS = [
    ("cash", "Cash", True, False),
    ("mobile_money", "Mobile money (EcoCash, OneMoney, InnBucks)", False, True),
    ("card", "Card (Visa, Mastercard, ZimSwitch)", False, True),
    ("bank_transfer", "Bank transfer", False, True),
]


def create(apps, schema_editor):
    PaymentMethod = apps.get_model("pos", "PaymentMethod")
    for i, (code, name, is_cash, asks_reference) in enumerate(METHODS):
        PaymentMethod.objects.get_or_create(code=code, defaults={"name": name, "is_cash": is_cash, "asks_reference": asks_reference, "position": i})


class Migration(migrations.Migration):
    dependencies = [("pos", "0001_initial")]
    operations = [migrations.RunPython(create, migrations.RunPython.noop)]
