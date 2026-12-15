"""Small, explicit catalogue builders for tests."""

from decimal import Decimal
from itertools import count

from django.utils import timezone

from apps.catalogue import services
from apps.inventory import services as inventory
from apps.pricing import services as pricing
from apps.catalogue.models import (Brand, Category, Product, ProductColour, ProductImage, ProductStatus, ProductVariant,
                                   SizeChart)

_n = count(1)


def category(name="Women's Clothing", group="clothing", **kw) -> Category:
    slug = kw.pop("slug", name.lower().replace("'", "").replace(" ", "-"))
    return Category.objects.get_or_create(slug=slug, defaults={"name": name, "group": group, **kw})[0]


def brand(name="Test Label") -> Brand:
    return Brand.objects.get_or_create(name=name, defaults={"slug": name.lower().replace(" ", "-")})[0]


def chart(slug="women", **kw) -> SizeChart:
    return SizeChart.objects.get_or_create(slug=slug, defaults={"name": slug.title(), "columns": ["Size", "Bust"], "rows": [["S", "84"]], **kw})[0]


def product(name=None, *, status=ProductStatus.PUBLISHED, cat=None, price="100", was=None, department="women", type="Dresses",
            colours=(("Black", "#1a1a1a"),), sizes=("S", "M"), stock=4, brand_name="Test Label", description="A plain test piece.",
            supplier=None, **kw) -> Product:
    i = next(_n)
    name = name or f"Test Piece {i}"
    p = Product.objects.create(
        style_code=f"T-{i:04d}", name=name, slug=f"{name.lower().replace(' ', '-')}-{i}", brand=brand(brand_name),
        department=department, category=cat or category(), product_type=type, description=description,
        status=status,
        published_at=timezone.now() if status == ProductStatus.PUBLISHED else None, **kw)
    for ci, (cname, hex_) in enumerate(colours):
        c = ProductColour.objects.create(product=p, name=cname, hex=hex_, position=ci)
        ProductImage.objects.create(colour=c, photo_id=f"photo-{i}-{ci}")
        for si, s in enumerate(sizes):
            v = ProductVariant.objects.create(product=p, colour=c, size=s, size_position=si, sku=f"T{i}-{ci}-{s}")
            inventory.set_initial_stock(inventory.record_for(v), stock)
    if price is not None:
        pricing.set_price(p, supplier if supplier is not None else (Decimal(price) / Decimal("1.3")).quantize(Decimal("0.01")),
                          Decimal(price), compare_at_price=Decimal(was) if was else None)
        p.refresh_from_db()
    services.refresh_search_vector(p)
    return p
