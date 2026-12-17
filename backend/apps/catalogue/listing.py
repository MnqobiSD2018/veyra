"""
A seller's listing: the product, its colours, sizes, stock, measurements, size chart and shipping details, saved
together from the seller's listing form (Part 5, Section A–G).

- New listings are drafts. Their stock and supplier price are kept on the listing until it is first submitted, so a
  draft's colours and sizes can be changed freely; after that, stock moves only through Inventory and prices through
  Pricing, and a size with stock history can't be deleted.
- The seller never sets the customer's price (Part 28): they give a supplier price and VEYRA decides the rest.
- Editing a live product sends it back for review when the change is significant (name, brand, category, department,
  type, colours) or is a low-risk change that ListingRules says needs review.
"""

import logging
import re
import secrets
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.db import transaction
from django.db.models import ProtectedError
from django.utils import timezone
from django.utils.text import slugify
from rest_framework.exceptions import ValidationError

from apps.pricing import services as pricing

from . import services
from .models import (Brand, Category, Group, ListingRules, LowRiskChange, MeasurementUnit, Product, ProductColour, ProductMeasurement,
                     ProductStatus, ProductVariant, SizeChart)

log = logging.getLogger("veyra.catalogue")
S = ProductStatus

MAX_COLOURS, MAX_SIZES, MAX_STOCK, MAX_TAGS = 12, 30, 10_000, 15
CM_PER_INCH = Decimal("2.54")

# Suggested sizes and measurements per kind of product. Sellers may also type their own sizes (Part 5, Section E).
SIZE_PRESETS = {
    Group.CLOTHING: [
        {"name": "Letter sizes", "sizes": ["XS", "S", "M", "L", "XL", "XXL", "XXXL"]},
        {"name": "UK dress sizes", "sizes": ["6", "8", "10", "12", "14", "16", "18", "20"]},
        {"name": "Waist (inches)", "sizes": ["28", "30", "32", "34", "36", "38", "40"]},
    ],
    Group.SHOES: [
        {"name": "EU sizes", "sizes": [str(n) for n in range(35, 47)]},
        {"name": "UK sizes", "sizes": ["3", "4", "5", "6", "7", "8", "9", "10", "11", "12"]},
    ],
    Group.BAGS: [{"name": "One size", "sizes": ["One size"]}],
    Group.WATCHES: [{"name": "One size", "sizes": ["One size"]}],
    Group.JEWELLERY: [{"name": "One size", "sizes": ["One size"]}, {"name": "Ring sizes", "sizes": ["J", "L", "N", "P", "R", "T"]}],
    Group.ACCESSORIES: [{"name": "One size", "sizes": ["One size"]}, {"name": "Letter sizes", "sizes": ["S", "M", "L"]}],
}
MEASUREMENTS = {
    Group.CLOTHING: ["Bust", "Chest", "Waist", "Hips", "Shoulder width", "Sleeve length", "Total length", "Inseam", "Rise"],
    Group.SHOES: ["Foot length", "Width"],
    Group.BAGS: ["Height", "Width", "Depth", "Strap length"],
    Group.WATCHES: ["Case diameter", "Strap width", "Strap length"],
    Group.JEWELLERY: ["Length", "Width", "Inner diameter"],
    Group.ACCESSORIES: ["Length", "Width", "Height"],
}


def _err(field: str, message: str):
    return ValidationError({field: [message]})


def _text(d: dict, key: str, label: str, limit: int, required: bool = True) -> str:
    v = str(d.get(key) or "").strip()
    if required and not v:
        raise _err(key, f"Enter the {label}.")
    if len(v) > limit:
        raise _err(key, f"Keep the {label} under {limit} characters.")
    return v


def _decimal(value, field: str, *, label: str, places: str = "0.01", low=Decimal("0"), high=Decimal("100000"), required=False):
    if value in (None, ""):
        if required:
            raise _err(field, f"Enter the {label}.")
        return None
    if isinstance(value, float):
        value = repr(value)
    try:
        d = Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_UP)
    except InvalidOperation:
        raise _err(field, f"Enter the {label} as a number.")
    if d < low or d > high:
        raise _err(field, f"Enter a {label} between {low} and {high}.")
    return d


def _int(value, field: str, *, label: str, low=0, high=MAX_STOCK, default=None):
    if value in (None, ""):
        return default
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise _err(field, f"Enter the {label} as a whole number.")
    if n < low or n > high:
        raise _err(field, f"Enter a {label} between {low} and {high}.")
    return n


def _brand(name: str, store) -> Brand:
    from apps.sellers.services import store_name

    name = name or store_name(store)
    brand = Brand.objects.filter(name__iexact=name).first()
    if brand:
        return brand
    base = slugify(name)[:70] or "brand"
    slug, n = base, 2
    while Brand.objects.filter(slug=slug).exists():
        slug, n = f"{base}-{n}", n + 1
    return Brand.objects.create(name=name[:80], slug=slug)


def _new_codes(name: str, store) -> tuple[str, str]:
    for _ in range(30):
        code = f"S{store.pk}-{secrets.randbelow(90000) + 10000}"[:20]
        if not Product.objects.filter(style_code=code).exists():
            slug = f"{slugify(name)[:120] or 'piece'}-{code.lower()}"
            return code, slug
    raise RuntimeError("No free style code.")


def _sku(product: Product, colour_index: int, size: str) -> str:
    base = f"{product.style_code}-{colour_index + 1}-{re.sub(r'[^A-Za-z0-9]+', '', size).upper() or 'X'}"[:36]
    sku, n = base, 2
    while ProductVariant.objects.filter(sku=sku).exists():
        sku, n = f"{base}-{n}"[:40], n + 1
    return sku


def check(d: dict, store, product: Product | None) -> dict:
    """Validate the whole form and return clean values. Errors use the form's field names."""
    category = Category.objects.filter(pk=d.get("category"), is_active=True).first()
    if category is None:
        raise _err("category", "Choose a category.")
    department = d.get("department") or ""
    if department not in {"women", "men", "unisex"}:
        raise _err("department", "Choose who it’s for.")
    tags = d.get("tags") or []
    if not isinstance(tags, list) or len(tags) > MAX_TAGS:
        raise _err("tags", f"Add up to {MAX_TAGS} tags.")
    tags = list(dict.fromkeys(t for t in (str(x).strip().lower()[:30] for x in tags) if t))

    colours = d.get("colours") or []
    if not isinstance(colours, list) or not colours:
        raise _err("colours", "Add at least one colour.")
    if len(colours) > MAX_COLOURS:
        raise _err("colours", f"Add up to {MAX_COLOURS} colours.")
    existing = {c.pk: c for c in product.colours.all()} if product else {}
    clean_colours, names, all_sizes = [], set(), []
    for i, c in enumerate(colours):
        field = f"colours.{i}"
        name = str(c.get("name") or "").strip()[:40]
        if not name:
            raise _err(f"{field}.name", "Name this colour.")
        if name.lower() in names:
            raise _err(f"{field}.name", f"{name} is listed twice.")
        names.add(name.lower())
        hex_ = str(c.get("hex") or "").strip()
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", hex_):
            raise _err(f"{field}.hex", "Choose a swatch colour.")
        cid = c.get("id")
        if cid is not None and cid not in existing:
            raise _err(f"{field}.id", "This colour belongs to another product.")
        sizes = c.get("sizes") or []
        if not isinstance(sizes, list) or not sizes:
            raise _err(f"{field}.sizes", f"Add at least one size for {name}.")
        if len(sizes) > MAX_SIZES:
            raise _err(f"{field}.sizes", f"Add up to {MAX_SIZES} sizes.")
        seen, clean_sizes = set(), []
        for j, sz in enumerate(sizes):
            label = str(sz.get("size") or "").strip()[:20]
            if not label:
                raise _err(f"{field}.sizes.{j}.size", "Enter the size.")
            if label.lower() in seen:
                raise _err(f"{field}.sizes.{j}.size", f"{label} is listed twice for {name}.")
            seen.add(label.lower())
            clean_sizes.append({"id": sz.get("id"), "size": label,
                                "stock": _int(sz.get("stock"), f"{field}.sizes.{j}.stock", label="stock", default=0)})
            if label not in all_sizes:
                all_sizes.append(label)
        clean_colours.append({"id": cid, "name": name, "hex": hex_.lower(), "sizes": clean_sizes})

    unit = d.get("measurement_unit") or MeasurementUnit.CM
    if unit not in MeasurementUnit.values:
        raise _err("measurement_unit", "Choose centimetres or inches.")
    measurements, keys = [], set()
    for i, m in enumerate(d.get("measurements") or []):
        size, mname = str(m.get("size") or "").strip(), str(m.get("name") or "").strip()[:40]
        if size not in all_sizes:
            raise _err(f"measurements.{i}.size", "Choose one of the product’s sizes.")
        if not mname:
            raise _err(f"measurements.{i}.name", "Say what is measured.")
        value = _decimal(m.get("value"), f"measurements.{i}.value", label="measurement", places="0.1", low=Decimal("0.1"),
                         high=Decimal("500"), required=True)
        if (size, mname.lower()) in keys:
            raise _err(f"measurements.{i}.name", f"{mname} is given twice for {size}.")
        keys.add((size, mname.lower()))
        cm = (value * CM_PER_INCH if unit == MeasurementUnit.INCH else value).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        measurements.append({"size": size, "name": mname, "value_cm": cm})

    chart = d.get("size_chart") or {"mode": "default"}
    mode = chart.get("mode", "default")
    if mode == "existing":
        found = SizeChart.objects.filter(pk=chart.get("id")).first()
        if found is None or (found.owner_id and found.owner_id != store.pk):
            raise _err("size_chart", "Choose one of VEYRA’s charts or your own.")
        chart = {"mode": mode, "chart": found}
    elif mode == "custom":
        columns = [str(c).strip()[:30] for c in chart.get("columns") or []]
        rows = [[str(x).strip()[:30] for x in r] for r in chart.get("rows") or [] if isinstance(r, list)]
        if len(columns) < 2 or not all(columns):
            raise _err("size_chart", "Give the chart a Size column and at least one measurement column.")
        if not rows or any(len(r) != len(columns) for r in rows) or len(rows) > 40:
            raise _err("size_chart", "Fill in every cell of every row (up to 40 rows).")
        chart = {"mode": mode, "columns": columns, "rows": rows, "note": str(chart.get("note") or "").strip()[:240]}
    elif mode != "default":
        raise _err("size_chart", "Choose a size chart.")

    return {
        "name": _text(d, "name", "product name", 120),
        "category": category,
        "brand": _text(d, "brand", "brand", 80, required=False),
        "department": department,
        "product_type": _text(d, "product_type", "product type", 60, required=False) or category.name,
        "description": _text(d, "description", "description", 4000),
        "material": _text(d, "material", "material", 300, required=False),
        "tags": tags,
        "supplier_price": _decimal(d.get("supplier_price"), "supplier_price", label="supplier price", low=Decimal("0.01"),
                                   required=product is None),
        "cost_price": _decimal(d.get("cost_price"), "cost_price", label="cost price"),
        "colours": clean_colours,
        "measurement_unit": unit,
        "measurements": measurements,
        "size_chart": chart,
        "weight_g": _int(d.get("weight_g"), "weight_g", label="weight", low=1, high=100_000),
        "package_length_cm": _decimal(d.get("package_length_cm"), "package_length_cm", label="length", places="0.1", high=Decimal("500")),
        "package_width_cm": _decimal(d.get("package_width_cm"), "package_width_cm", label="width", places="0.1", high=Decimal("500")),
        "package_height_cm": _decimal(d.get("package_height_cm"), "package_height_cm", label="height", places="0.1", high=Decimal("500")),
        "dispatch_days": _int(d.get("dispatch_days"), "dispatch_days", label="dispatch time", low=0, high=30, default=2),
        "fulfilment_note": _text(d, "fulfilment_note", "fulfilment note", 300, required=False),
    }


def _apply_chart(product: Product, chart: dict, store) -> None:
    mode = chart["mode"]
    old = product.size_chart if product.size_chart_id and product.size_chart.owner_id == store.pk else None
    if mode == "default":
        product.size_chart = None
    elif mode == "existing":
        product.size_chart = chart["chart"]
    else:
        target = old if old and old.products.exclude(pk=product.pk).count() == 0 else None
        if target is None:
            base = slugify(f"{product.style_code}-chart")[:70]
            target = SizeChart(owner=store, slug=base, name=f"{product.name} size chart"[:80])
        target.columns, target.rows, target.note = chart["columns"], chart["rows"], chart["note"]
        target.name = f"{product.name} size chart"[:80]
        target.save()
        product.size_chart = target


def _snapshot(product: Product) -> dict:
    """What a change is compared against to decide whether it needs another review."""
    return {
        "major": (product.name, product.brand_id, product.category_id, product.department, product.product_type,
                  tuple((c.pk, c.name, c.hex) for c in product.colours.order_by("pk"))),
        LowRiskChange.DESCRIPTION: (product.description, product.material),
        LowRiskChange.TAGS: tuple(product.tags or []),
        LowRiskChange.SHIPPING: (product.weight_g, product.package_length_cm, product.package_width_cm, product.package_height_cm,
                                 product.dispatch_days, product.fulfilment_note),
        LowRiskChange.MEASUREMENTS: (product.size_chart_id, tuple(product.measurements.order_by("size", "name").values_list("size", "name", "value_cm")),
                                    tuple(product.size_chart.rows) if product.size_chart_id else ()),
        LowRiskChange.STOCK_SIZES: tuple(product.variants.order_by("pk").values_list("colour_id", "size")),
    }


@transaction.atomic
def save(store, user, data: dict, product: Product | None = None) -> Product:
    if product is not None:
        product = Product.objects.select_for_update().get(pk=product.pk)
    d = check(data, store, product)
    fresh = product is None or (product.status == S.DRAFT and product.submitted_at is None)
    before = _snapshot(product) if product else None

    if product is None:
        code, slug = _new_codes(d["name"], store)
        product = Product(style_code=code, slug=slug, seller=store, status=S.DRAFT)
    product.name, product.category, product.brand = d["name"], d["category"], _brand(d["brand"], store)
    product.department, product.product_type = d["department"], d["product_type"]
    product.description, product.material, product.tags = d["description"], d["material"], d["tags"]
    product.cost_price, product.measurement_unit = d["cost_price"], d["measurement_unit"]
    for f in ["weight_g", "package_length_cm", "package_width_cm", "package_height_cm", "dispatch_days", "fulfilment_note"]:
        setattr(product, f, d[f])
    if fresh and d["supplier_price"] is not None:
        product.draft_supplier_price = d["supplier_price"]
    product.save()
    _apply_chart(product, d["size_chart"], store)
    product.save(update_fields=["size_chart"])

    _save_colours(product, d["colours"], fresh, user)
    product.measurements.all().delete()
    ProductMeasurement.objects.bulk_create([ProductMeasurement(product=product, position=i, **m) for i, m in enumerate(d["measurements"])])

    if not fresh and d["supplier_price"] is not None:
        current = pricing.pricing_for(product)
        if current.supplier_price != d["supplier_price"]:
            pricing.submit_supplier_price(product, d["supplier_price"], user)

    services.refresh_search_vector(product)
    if before is not None and product.status in {S.APPROVED, S.PUBLISHED}:
        _review_again_if_needed(product, before, user)
    return product


def _save_colours(product: Product, colours: list[dict], fresh: bool, user) -> None:
    from apps.inventory import services as inventory

    keep_colours = set()
    for ci, c in enumerate(colours):
        colour = ProductColour.objects.get(pk=c["id"]) if c["id"] else ProductColour(product=product)
        colour.name, colour.hex, colour.position = c["name"], c["hex"], ci
        colour.save()
        keep_colours.add(colour.pk)
        existing = {v.pk: v for v in colour.variants.all()}
        by_size = {v.size.lower(): v for v in existing.values()}
        keep = set()
        for si, sz in enumerate(c["sizes"]):
            v = existing.get(sz["id"]) if sz["id"] else by_size.get(sz["size"].lower())
            if v is None:
                v = ProductVariant(product=product, colour=colour, sku=_sku(product, ci, sz["size"]))
                is_new = True
            else:
                is_new = False
            v.size, v.size_position = sz["size"], si
            if fresh:
                v.planned_stock = sz["stock"]
            v.save()
            keep.add(v.pk)
            if is_new and not fresh and sz["stock"]:
                inventory.set_initial_stock(inventory.record_for(v), sz["stock"], user, reason="New size added to the listing")
        for v in existing.values():
            if v.pk not in keep:
                _remove_variant(v)
    for colour in product.colours.exclude(pk__in=keep_colours):
        for v in colour.variants.all():
            _remove_variant(v)
        try:
            colour.delete()
        except ProtectedError:
            raise _err("colours", f"{colour.name} has photos or sales history and can’t be removed. Archive the product instead.")


def _remove_variant(v: ProductVariant) -> None:
    try:
        with transaction.atomic():
            v.delete()
    except ProtectedError:
        raise _err("colours", f"{v.colour.name} {v.size} has stock history, so it can’t be removed. Set its stock to 0 under Inventory instead.")


def _review_again_if_needed(product: Product, before: dict, user) -> None:
    after = _snapshot(product)
    rules = ListingRules.current()
    changed = [k for k in after if after[k] != before[k]]
    reasons = [k for k in changed if k == "major" or rules.needs_review(k)]
    if not reasons:
        return
    was_live = product.status == S.PUBLISHED
    product.status, product.submitted_at, product.review_note = S.PENDING, timezone.now(), ""
    product.save(update_fields=["status", "submitted_at", "review_note", "updated_at"])
    log.info("product %s back to review after an edit by user %s (%s)", product.style_code, user.pk, ", ".join(reasons))
    from apps.notifications.services import backend, notify_staff

    notify_staff("staff.product_review", title=f"Changed product to review: {product.name}",
                 body=f"{product.name} ({product.style_code}) was edited by its seller" + (" and has left the shop until it’s approved." if was_live else "."),
                 link=backend(f"/django-admin/catalogue/product/{product.pk}/change/"), action="Review it")


def options(store) -> dict:
    cats = Category.objects.filter(is_active=True).select_related("parent").order_by("position", "name")
    charts = SizeChart.objects.filter(owner__isnull=True) | SizeChart.objects.filter(owner=store)
    return {
        "categories": [{"id": c.pk, "name": c.name, "parent": c.parent_id, "group": c.group,
                        "has_children": any(x.parent_id == c.pk for x in cats)} for c in cats],
        "departments": [{"value": v, "label": l} for v, l in [("women", "Women"), ("men", "Men"), ("unisex", "Everyone")]],
        "size_presets": {g: SIZE_PRESETS.get(g, []) for g in Group.values},
        "measurements": {g: MEASUREMENTS.get(g, []) for g in Group.values},
        "size_charts": [{"id": c.pk, "name": c.name, "standard": c.owner_id is None, "columns": c.columns, "rows": c.rows}
                        for c in charts.order_by("owner", "name")],
        "review_rules": ListingRules.current().review_low_risk,
    }
