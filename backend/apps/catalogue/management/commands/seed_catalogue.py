"""Load (or remove) VEYRA's sample catalogue: 81 products from fictional brands, clearly marked as seed data."""

import json
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from apps.catalogue import services
from apps.inventory import services as inventory
from apps.pricing import services as pricing
from apps.pricing.models import PricingStatus, ProductPricing

#: Sample data only: a supplier price that a 30% markup turns into the seed's retail price.
SEED_MARKUP = Decimal("1.30")
from apps.catalogue.models import (Brand, Category, Collection, CollectionItem, Product, ProductColour, ProductImage,
                                   ProductMeasurement, ProductStatus, ProductVariant, SizeChart)

SEED_FILE = Path(__file__).resolve().parents[2] / "seed" / "catalogue.json"


def spread(total: int, slots: list[tuple[str, str]]) -> dict[tuple[str, str], int]:
    """Share a product's stock across its colour-and-size variants, earliest slots first."""
    if not slots:
        return {}
    base, extra = divmod(total, len(slots))
    return {slot: base + (1 if i < extra else 0) for i, slot in enumerate(slots)}


class Command(BaseCommand):
    help = "Load the sample catalogue (marked is_seed) or remove it with --remove. Safe to run again."

    def add_arguments(self, parser):
        parser.add_argument("--remove", action="store_true", help="Delete every seed product, brand and collection.")
        parser.add_argument("--allow-production", action="store_true", help="Required when DEBUG is off.")

    def handle(self, *args, remove=False, allow_production=False, **options):
        if not settings.DEBUG and not allow_production and not getattr(settings, "TESTING", False):
            raise CommandError("DEBUG is off. Sample products would appear in a live shop; pass --allow-production if you mean it.")
        if remove:
            self.remove()
        else:
            self.load(json.loads(SEED_FILE.read_text(encoding="utf-8")))

    @transaction.atomic
    def remove(self):
        products = Product.objects.filter(is_seed=True)
        n = products.count()
        from apps.orders.models import OrderLine  # orders are financial records: never deleted to tidy up samples

        ordered = OrderLine.objects.filter(product__in=products).values("suborder__order").distinct().count()
        if ordered:
            raise CommandError(f"{ordered} order(s) include seed products. Orders are permanent records, so the sample "
                               "catalogue can't be removed from this database. Use a fresh database for launch.")
        Collection.objects.filter(is_seed=True).delete()
        inventory.purge_ledger_for(products)
        pricing.purge_history_for(products)  # the one sanctioned deletion of stock history: sample data only
        products.delete()
        Brand.objects.filter(is_seed=True, products__isnull=True).delete()
        self.stdout.write(self.style.SUCCESS(f"Removed {n} seed products. Categories and size charts were kept."))

    @transaction.atomic
    def load(self, data):
        charts = {}
        for c in data["size_charts"]:
            charts[c["slug"]], _ = SizeChart.objects.update_or_create(
                slug=c["slug"], defaults={"name": c["name"], "columns": c["columns"], "rows": c["rows"], "note": c["note"], "owner": None})

        categories = {}

        def add_category(node, parent, position):
            cat, _ = Category.objects.update_or_create(slug=node["slug"], defaults={
                "name": node["name"], "group": node["group"], "parent": parent, "position": position,
                "size_chart": charts.get(node.get("size_chart")), "attributes": node.get("attributes", [])})
            categories[cat.slug] = cat
            for i, child in enumerate(node.get("children", [])):
                add_category(child, cat, i)

        for i, node in enumerate(data["categories"]):
            add_category(node, None, i)

        brands = {}
        for name in data["brands"]:
            brand, created = Brand.objects.get_or_create(name=name, defaults={"slug": slugify(name), "is_seed": True})
            brands[name] = brand

        now = timezone.now()
        for item in data["products"]:
            self.load_product(item, brands, categories, charts, now)

        for position, c in enumerate(data["collections"]):
            collection, _ = Collection.objects.update_or_create(slug=c["slug"], defaults={
                "title": c["title"], "intro": c["intro"], "photo_id": c["photo_id"], "focus": c["focus"],
                "is_listed": c["listed"], "position": position, "is_seed": True})
            collection.items.all().delete()
            by_slug = dict(Product.objects.filter(slug__in=c["products"]).values_list("slug", "pk"))
            CollectionItem.objects.bulk_create([CollectionItem(collection=collection, product_id=by_slug[s], position=i)
                                                for i, s in enumerate(c["products"]) if s in by_slug])

        self.stdout.write(self.style.SUCCESS(
            f"Loaded {len(data['products'])} seed products, {len(brands)} brands, {len(categories)} categories, "
            f"{len(charts)} size charts and {len(data['collections'])} collections."))

    def load_product(self, item, brands, categories, charts, now):
        product, _ = Product.objects.update_or_create(style_code=item["style_code"], defaults={
            "name": item["name"], "slug": item["slug"], "brand": brands[item["brand"]], "department": item["department"],
            "category": categories[item["category"]], "product_type": item["type"], "description": item["description"],
            "material": item["material"],
            "size_chart": charts.get(item.get("size_chart")), "measurement_unit": item.get("measurement_unit", "cm"),
            "status": ProductStatus.PUBLISHED, "published_at": now - timedelta(hours=400 - item["recency"]),
            "is_featured": item["featured"], "is_new": item["is_new"], "is_best_seller": item["best_seller"],
            "units_sold": item["units_sold"], "merchandising_rank": item["units_sold"] % 97, "is_seed": True,
        })
        # Colours and variants are updated in place: variants carry stock history, which is never thrown away.
        product.measurements.all().delete()

        slots, colour_rows = [], []
        for ci, c in enumerate(item["colours"]):
            colour, _ = ProductColour.objects.update_or_create(product=product, name=c["name"], defaults={"hex": c["hex"], "position": ci})
            colour_rows.append(colour)
            colour.images.all().delete()
            ProductImage.objects.bulk_create([
                ProductImage(colour=colour, photo_id=img["id"], zoom=img.get("zoom"), focus_x=img.get("x"), focus_y=img.get("y"),
                             alt=f"{item['name']} in {c['name']}", position=ii)
                for ii, img in enumerate(c["images"])])

        # Every colour gets stock before any gets more, and middle sizes before the edges, as a buyer would order.
        sizes = [x for x in item["sizes"] if x not in item["sold_out_sizes"]]
        middle = (len(sizes) - 1) / 2
        for size in sorted(sizes, key=lambda x: (abs(sizes.index(x) - middle), sizes.index(x))):
            slots += [(c["name"], size) for c in item["colours"]]
        stock = spread(item["stock"], slots)
        for colour in colour_rows:
            for si, size in enumerate(item["sizes"]):
                variant, _ = ProductVariant.objects.update_or_create(colour=colour, size=size, defaults={
                    "product": product, "size_position": si,
                    "sku": f"{item['style_code']}-{slugify(colour.name).upper()}-{slugify(size).upper()}"})
                record = inventory.record_for(variant)
                # Opening stock only once. On later runs the ledger is the truth, and sales or restocks are kept.
                if not record.movements.exists():
                    inventory.set_initial_stock(record, stock.get((colour.name, size), 0), reason="Seed data opening stock")

        # Prices go through Pricing like any other product. Set once; after that the price history is the truth.
        if not ProductPricing.objects.filter(product=product).exclude(status=PricingStatus.AWAITING).exists():
            retail = Decimal(str(item["price"]))
            pricing.set_price(product, (retail / SEED_MARKUP).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), retail,
                              compare_at_price=Decimal(str(item["compare_at_price"])) if item.get("compare_at_price") else None,
                              note="Sample pricing for seed data")

        if m := item.get("measurements"):
            ProductMeasurement.objects.bulk_create([
                ProductMeasurement(product=product, size=size, name=name, value_cm=Decimal(str(v)), position=i)
                for size, values in m["rows"].items() for i, (name, v) in enumerate(zip(m["columns"], values))])
        services.refresh_search_vector(product)
