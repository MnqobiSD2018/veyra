from decimal import Decimal

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from ..models import Category, Collection, MeasurementUnit, Product, ProductImage, SizeChart
from ..services import allowed_actions, stock_status

CM_PER_INCH = Decimal("2.54")


class ImageSerializer(serializers.ModelSerializer):
    """The storefront's `Shot`: a photograph id, optionally zoomed in on a focal point."""

    id = serializers.CharField(source="photo_id")
    zoom = serializers.FloatField(allow_null=True)
    x = serializers.FloatField(source="focus_x", allow_null=True)
    y = serializers.FloatField(source="focus_y", allow_null=True)

    class Meta:
        model = ProductImage
        fields = ["id", "zoom", "x", "y", "alt"]

    def to_representation(self, instance):
        # Leave out empty crop details so a plain photograph stays a plain photograph.
        return {k: v for k, v in super().to_representation(instance).items() if v not in (None, "")}


class ColourSerializer(serializers.Serializer):
    name = serializers.CharField()
    hex = serializers.CharField()
    images = ImageSerializer(many=True)


class VariantSerializer(serializers.Serializer):
    colour = serializers.CharField(source="colour.name")
    size = serializers.CharField()
    stock = serializers.IntegerField(source="available")


def offer_of(p):
    """The product's live promotional price, worked out once per product (in bulk for lists)."""
    if not hasattr(p, "_offer"):
        from apps.promotions import offers

        p._offer = offers.offer_for(p)
    return p._offer


class ProductListSerializer(serializers.ListSerializer):
    def to_representation(self, data):
        from apps.promotions import offers

        items = list(data.all() if hasattr(data, "all") else data)
        missing = [p for p in items if not hasattr(p, "_offer")]
        found = offers.offers_for(missing)
        for p in missing:
            p._offer = found.get(p.pk)
        return super().to_representation(items)


class OfferSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=["deal", "flash"], help_text="deal: the $2 Edit; flash: a flash sale.")
    label = serializers.CharField()
    ends_at = serializers.DateTimeField(allow_null=True)
    units_left = serializers.IntegerField(allow_null=True, help_text="$2 Edit: units left at $2.")
    per_order_limit = serializers.IntegerField(allow_null=True, help_text="$2 Edit: the most one order can have at $2.")


class ProductCardSerializer(serializers.ModelSerializer):
    """Everything a product card, the bag and the quick views need. Prices come from here, never from the browser."""

    id = serializers.SerializerMethodField()
    brand = serializers.CharField(source="brand.name")
    group = serializers.CharField(source="category.group")
    category = serializers.CharField(source="category.name")
    type = serializers.CharField(source="product_type")
    price = serializers.SerializerMethodField(help_text="What the shopper pays now, promotions included.")
    original_price = serializers.SerializerMethodField(help_text="The earlier price, shown struck through.")
    offer = serializers.SerializerMethodField()
    colours = ColourSerializer(many=True)
    variants = VariantSerializer(many=True)
    sizes = serializers.SerializerMethodField()
    sold_out_sizes = serializers.SerializerMethodField()
    stock = serializers.SerializerMethodField()
    stock_status = serializers.SerializerMethodField()
    featured = serializers.BooleanField(source="is_featured")
    best_seller = serializers.BooleanField(source="is_best_seller")

    class Meta:
        model = Product
        fields = ["id", "style_code", "slug", "name", "brand", "department", "group", "category", "type", "description", "material",
                  "price", "original_price", "offer", "colours", "variants", "sizes", "sold_out_sizes", "stock", "stock_status",
                  "featured", "is_new", "best_seller", "units_sold", "published_at"]
        list_serializer_class = ProductListSerializer

    def get_id(self, p) -> str:
        return str(p.pk)

    @staticmethod
    def _money(v) -> float | None:
        return None if v is None else float(v)

    def get_price(self, p) -> float | None:
        offer = offer_of(p)
        return self._money(offer.unit_price if offer else p.price)

    def get_original_price(self, p) -> float | None:
        offer = offer_of(p)
        return self._money(p.price if offer else p.compare_at_price)

    @extend_schema_field(OfferSerializer(allow_null=True))
    def get_offer(self, p):
        offer = offer_of(p)
        if offer is None:
            return None
        return {"kind": offer.kind, "label": offer.label, "ends_at": offer.ends_at, "units_left": offer.units_left,
                "per_order_limit": offer.per_order_limit}

    def get_sizes(self, p) -> list[str]:
        seen = []
        for v in p.variants.all():
            if v.size not in seen:
                seen.append(v.size)
        return seen

    def get_sold_out_sizes(self, p) -> list[str]:
        left = {}
        for v in p.variants.all():
            left[v.size] = left.get(v.size, 0) + v.available
        return [s for s, n in left.items() if n <= 0]

    def get_stock(self, p) -> int:
        return p.stock_total if hasattr(p, "stock_total") else sum(v.available for v in p.variants.all())

    def get_stock_status(self, p) -> str:
        return stock_status(self.get_stock(p))


class SizeChartSerializer(serializers.ModelSerializer):
    standard = serializers.BooleanField(source="is_standard", read_only=True)

    class Meta:
        model = SizeChart
        fields = ["id", "name", "slug", "columns", "rows", "note", "standard"]

    def validate(self, attrs):
        chart = SizeChart(**{**({f: getattr(self.instance, f) for f in ("columns", "rows")} if self.instance else {}), **attrs})
        chart.clean()
        return attrs


class ProductDetailSerializer(ProductCardSerializer):
    attributes = serializers.JSONField()
    size_chart = serializers.SerializerMethodField()
    measurements = serializers.SerializerMethodField()

    class Meta(ProductCardSerializer.Meta):
        fields = [*ProductCardSerializer.Meta.fields, "attributes", "size_chart", "measurements"]

    def get_size_chart(self, p) -> dict | None:
        chart = p.effective_size_chart()
        return SizeChartSerializer(chart).data if chart else None

    def get_measurements(self, p) -> dict | None:
        """Garment measurements as a table in the product's chosen unit, or null when there are none."""
        rows = list(p.measurements.all())
        if not rows:
            return None
        inches = p.measurement_unit == MeasurementUnit.INCH
        names = list(dict.fromkeys(m.name for m in rows))
        table: dict[str, dict[str, str]] = {}
        for m in rows:
            value = (m.value_cm / CM_PER_INCH).quantize(Decimal("0.1")) if inches else m.value_cm
            table.setdefault(m.size, {})[m.name] = f"{value.normalize():f}"
        order = self.get_sizes(p)
        sizes = sorted(table, key=lambda s: order.index(s) if s in order else len(order))
        return {"unit": p.measurement_unit, "columns": names, "rows": [[s, *(table[s].get(n, "") for n in names)] for s in sizes]}


class CategorySerializer(serializers.ModelSerializer):
    children = serializers.SerializerMethodField()
    size_chart = serializers.SlugRelatedField(slug_field="slug", queryset=SizeChart.objects.filter(owner=None), allow_null=True, required=False)
    parent = serializers.SlugRelatedField(slug_field="slug", queryset=Category.objects.all(), allow_null=True, required=False)

    class Meta:
        model = Category
        fields = ["id", "name", "slug", "parent", "group", "description", "attributes", "size_chart", "position", "is_active", "children"]

    def get_children(self, c) -> list[dict]:
        kids = [k for k in self.context.get("all", []) if k.parent_id == c.pk]
        return CategorySerializer(kids, many=True, context=self.context).data

    def validate(self, attrs):
        current = {f: getattr(self.instance, f) for f in ("name", "slug", "group", "attributes", "parent")} if self.instance else {}
        c = Category(pk=getattr(self.instance, "pk", None), **{**current, **{k: v for k, v in attrs.items()}})
        c.clean()
        return attrs


class CollectionSerializer(serializers.ModelSerializer):
    image = serializers.CharField(source="photo_id")

    class Meta:
        model = Collection
        fields = ["slug", "title", "intro", "image", "focus"]


class ManagedProductSerializer(serializers.ModelSerializer):
    """A product as staff see it in the review queue."""

    id = serializers.CharField(source="pk", read_only=True)
    brand = serializers.CharField(source="brand.name")
    category = serializers.CharField(source="category.name")
    seller = serializers.CharField(source="seller.email", allow_null=True, default=None)
    price = serializers.DecimalField(max_digits=10, decimal_places=2, coerce_to_string=False, allow_null=True, read_only=True)
    pricing_status = serializers.SerializerMethodField(help_text="Pricing is reviewed apart from the product: awaiting, approved or suspended.")
    actions = serializers.SerializerMethodField()

    store = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = ["id", "style_code", "slug", "name", "brand", "category", "seller", "store", "price", "pricing_status", "status",
                  "submitted_at", "reviewed_at", "review_note", "published_at", "is_seed", "is_featured", "is_new", "is_best_seller",
                  "actions"]
        read_only_fields = [f for f in fields if f not in ("is_featured", "is_new", "is_best_seller")]

    def get_store(self, p) -> str:
        profile = getattr(p.seller, "seller_profile", None) if p.seller_id else None
        return profile.store_name if profile else ("VEYRA" if not p.seller_id else p.seller.email)

    def get_pricing_status(self, p) -> str:
        pricing = getattr(p, "pricing", None)  # a missing one raises a subclass of AttributeError
        return pricing.status if pricing else "awaiting"

    def get_actions(self, p) -> list[str]:
        return allowed_actions(p)


class ManagedProductDetailSerializer(ManagedProductSerializer):
    """Everything a moderator needs to judge a listing: the text, colours, sizes, measurements and shipping details."""

    colours = serializers.SerializerMethodField()
    department = serializers.CharField(read_only=True)
    missing = serializers.SerializerMethodField()

    measurements = serializers.SerializerMethodField()

    class Meta(ManagedProductSerializer.Meta):
        fields = ManagedProductSerializer.Meta.fields + [
            "department", "product_type", "description", "material", "tags", "measurement_unit", "weight_g", "package_length_cm",
            "package_width_cm", "package_height_cm", "dispatch_days", "fulfilment_note", "colours", "missing", "measurements"]
        read_only_fields = [f for f in fields if f not in ("is_featured", "is_new", "is_best_seller")]

    def get_colours(self, p) -> list[dict]:
        return [{"name": c.name, "hex": c.hex, "sizes": [v.size for v in c.variants.all()]} for c in p.colours.all()]

    def get_measurements(self, p) -> list[dict]:
        return [{"size": m.size, "name": m.name, "value_cm": str(m.value_cm)} for m in p.measurements.all()]

    def get_missing(self, p) -> list[str]:
        from ..services import missing_for_review
        return missing_for_review(p) if p.status in ("draft", "pending", "rejected") else []


class ManageCollectionSerializer(serializers.ModelSerializer):
    products = serializers.SerializerMethodField()

    class Meta:
        model = Collection
        fields = ["id", "slug", "title", "intro", "photo_id", "focus", "is_listed", "position", "products"]
        read_only_fields = ["id", "products"]

    def get_products(self, c) -> list[dict]:
        return [{"id": i.product_id, "name": i.product.name, "style_code": i.product.style_code, "status": i.product.status}
                for i in c.items.select_related("product")]


class TransitionSerializer(serializers.Serializer):
    note = serializers.CharField(required=False, allow_blank=True, max_length=2000)

