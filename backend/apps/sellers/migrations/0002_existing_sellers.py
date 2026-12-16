"""Sellers created before applications existed were set up by VEYRA directly: give each an approved store profile."""

from django.db import migrations
from django.utils import timezone
from django.utils.text import slugify


def forwards(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    Profile = apps.get_model("sellers", "SellerProfile")
    Event = apps.get_model("sellers", "SellerEvent")
    taken = {n.lower() for n in Profile.objects.values_list("store_name", flat=True)}
    slugs = set(Profile.objects.values_list("slug", flat=True))
    now = timezone.now()
    for user in User.objects.filter(account_type="seller", seller_profile__isnull=True):
        base = f"{user.first_name} {user.last_name}".strip() or user.email.split("@")[0]
        name, n = base[:60], 2
        while name.lower() in taken:
            name, n = f"{base[:56]} {n}", n + 1
        taken.add(name.lower())
        slug, n = slugify(name) or "store", 2
        while slug in slugs:
            slug, n = f"{slugify(name)}-{n}", n + 1
        slugs.add(slug)
        p = Profile.objects.create(user=user, status="approved", store_name=name, slug=slug, phone=user.phone or "",
                                   city="", address="", submitted_at=now, approved_at=now, reviewed_at=now)
        Event.objects.create(profile=p, kind="approved", note="Seller set up by VEYRA before applications existed.")


class Migration(migrations.Migration):
    dependencies = [("sellers", "0001_initial"), ("accounts", "0003_alter_user_account_type")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
