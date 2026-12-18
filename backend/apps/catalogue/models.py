"""The catalogue: categories, brands, size charts, products with colours, images and size variants, and collections."""

from decimal import Decimal

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVectorField
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models

from apps.core.models import TimeStampedModel

hex_colour = RegexValidator(r"^#[0-9a-fA-F]{6}$", "Use a six-digit hex colour such as #1a1a1a.")


class Department(models.TextChoices):
    WOMEN = "women", "Women"
    MEN = "men", "Men"
    UNISEX = "unisex", "Unisex"


class Group(models.TextChoices):
    """The storefront department a category belongs to."""

    CLOTHING = "clothing", "Clothing"
    SHOES = "shoes", "Shoes"
    BAGS = "bags", "Bags"
    WATCHES = "watches", "Watches"
    JEWELLERY = "jewellery", "Jewellery"
    ACCESSORIES = "accessories", "Accessories"


class MeasurementUnit(models.TextChoices):
    CM = "cm", "Centimetres"
    INCH = "in", "Inches"


class SizeChart(TimeStampedModel):
    """A table shown in the size guide. VEYRA's standard charts have no owner; sellers can add their own (Step 10)."""

    name = models.CharField(max_length=80)
    slug = models.SlugField(max_length=80, unique=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="size_charts",
                              help_text="Empty for VEYRA's standard charts.")
    columns = models.JSONField(default=list, help_text='Column headings, e.g. ["Size", "Bust", "Waist"].')
    rows = models.JSONField(default=list, help_text="One list of cells per row, the same length as the headings.")
    note = models.CharField(max_length=240, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def is_standard(self) -> bool:
        return self.owner_id is None

    def clean(self):
        if not self.columns or not all(isinstance(c, str) and c.strip() for c in self.columns):
            raise ValidationError({"columns": "Give at least one column heading."})
        if not isinstance(self.rows, list) or any(not isinstance(r, list) or len(r) != len(self.columns) for r in self.rows):
            raise ValidationError({"rows": "Every row needs one cell for each column."})


class Category(TimeStampedModel):
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="children")
    name = models.CharField(max_length=80)
    slug = models.SlugField(max_length=80, unique=True)
    group = models.CharField(max_length=20, choices=Group.choices)
    description = models.TextField(blank=True)
    attributes = models.JSONField(default=list, blank=True,
                                  help_text='Details every product in this category can describe, e.g. ["Fit", "Lining"].')
    size_chart = models.ForeignKey(SizeChart, null=True, blank=True, on_delete=models.SET_NULL, related_name="categories",
                                   help_text="Used for products that do not choose their own chart.")
    position = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["position", "name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return f"{self.parent.name} › {self.name}" if self.parent_id else self.name

    def clean(self):
        node, seen = self.parent, {self.pk}
        while node is not None:
            if node.pk in seen:
                raise ValidationError({"parent": "A category cannot sit inside itself."})
            seen.add(node.pk)
            node = node.parent
        if self.parent_id and self.parent.group != self.group:
            raise ValidationError({"group": "A category must be in the same department as its parent."})
        if not isinstance(self.attributes, list) or not all(isinstance(a, str) and a.strip() for a in self.attributes):
            raise ValidationError({"attributes": "Give a list of attribute names."})

    def effective_size_chart(self):
        node = self
        while node is not None:
            if node.size_chart_id:
                return node.size_chart
            node = node.parent
        return None


class Brand(TimeStampedModel):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=80, unique=True)
    is_seed = models.BooleanField(default=False, help_text="Sample data loaded by seed_catalogue.")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class ProductStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    PENDING = "pending", "Pending review"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    PUBLISHED = "published", "Published"
    ARCHIVED = "archived", "Archived"


class Product(TimeStampedModel):
    style_code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True)
    brand = models.ForeignKey(Brand, on_delete=models.PROTECT, related_name="products")
    seller = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="products",
                               help_text="Empty for VEYRA's own stock. Must be an approved seller to sell.")
    department = models.CharField(max_length=10, choices=Department.choices)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    product_type = models.CharField("type", max_length=60, help_text='A finer browsing label, e.g. "Dresses".')
    description = models.TextField()
    material = models.CharField(max_length=300, blank=True)
    attributes = models.JSONField(default=dict, blank=True, help_text="Values for the category's attributes.")

    # Written only by apps.pricing when a price is approved; empty until then. Kept here so listings can filter and sort on it.
    price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(Decimal("0.01"))],
                                help_text="The approved retail price. Set in Pricing, not here.")
    compare_at_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True,
                                           help_text="The earlier price, shown struck through. Must be higher than the price.")

    size_chart = models.ForeignKey(SizeChart, null=True, blank=True, on_delete=models.SET_NULL, related_name="products",
                                   help_text="Leave empty to use the category's chart.")
    measurement_unit = models.CharField(max_length=2, choices=MeasurementUnit.choices, default=MeasurementUnit.CM,
                                        help_text="How this product's own measurements are shown.")

    # Set by the seller in the listing form (Step 13).
    tags = models.JSONField(default=list, blank=True, help_text='Search words, e.g. ["linen", "summer"].')
    cost_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(Decimal("0"))],
                                     help_text="What the piece costs the seller. Private to the seller's own analytics.")
    weight_g = models.PositiveIntegerField("weight (g)", null=True, blank=True)
    package_length_cm = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True)
    package_width_cm = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True)
    package_height_cm = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True)
    draft_supplier_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, editable=False,
                                               help_text="Supplier price entered on a draft; sent to Pricing when it is first submitted.")
    dispatch_days = models.PositiveSmallIntegerField(default=2, help_text="Working days the seller needs to prepare an order.")
    fulfilment_note = models.CharField(max_length=300, blank=True, help_text="Anything the seller wants VEYRA to know about fulfilling it.")

    status = models.CharField(max_length=10, choices=ProductStatus.choices, default=ProductStatus.DRAFT, db_index=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    review_note = models.TextField(blank=True, help_text="Why it was rejected, shown to the seller.")
    published_at = models.DateTimeField(null=True, blank=True, db_index=True)
    archived_at = models.DateTimeField(null=True, blank=True)

    is_featured = models.BooleanField(default=False)
    is_new = models.BooleanField("new arrival", default=False)
    is_best_seller = models.BooleanField("best seller", default=False)
    units_sold = models.PositiveIntegerField(default=0)
    merchandising_rank = models.IntegerField(default=0, help_text="Higher appears earlier in Recommended.")
    is_seed = models.BooleanField(default=False, help_text="Sample data loaded by seed_catalogue.")

    search_vector = SearchVectorField(null=True, editable=False)

    class Meta:
        ordering = ["-published_at", "-id"]
        indexes = [GinIndex(fields=["search_vector"]), models.Index(fields=["status", "department"])]

    def __str__(self):
        return f"{self.name} ({self.style_code})"

    def clean(self):
        if self.compare_at_price is not None and self.price is not None and self.compare_at_price <= self.price:
            raise ValidationError({"compare_at_price": "The earlier price must be higher than the current price."})
        if self.category_id and self.attributes:
            allowed = set(self.category.attributes)
            unknown = set(self.attributes) - allowed
            if unknown:
                raise ValidationError({"attributes": f"{', '.join(sorted(unknown))} is not an attribute of {self.category.name}."})

    @property
    def group(self) -> str:
        return self.category.group

    def effective_size_chart(self):
        return self.size_chart or self.category.effective_size_chart()


class ProductColour(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="colours")
    name = models.CharField(max_length=40)
    hex = models.CharField(max_length=7, validators=[hex_colour])
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]
        constraints = [models.UniqueConstraint(fields=["product", "name"], name="unique_colour_per_product")]

    def __str__(self):
        return self.name


class ProductImage(models.Model):
    """A photograph of one colour. A zoom and focal point turn one photograph into a close-up of a detail."""

    colour = models.ForeignKey(ProductColour, on_delete=models.CASCADE, related_name="images")
    photo_id = models.CharField(max_length=120, help_text="An Unsplash photograph id, or the path of an uploaded photo VEYRA processed (/media/products/...).")
    alt = models.CharField(max_length=200, blank=True)
    zoom = models.DecimalField(max_digits=3, decimal_places=2, null=True, blank=True,
                               validators=[MinValueValidator(Decimal("1")), MaxValueValidator(Decimal("4"))])
    focus_x = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0), MaxValueValidator(1)])
    focus_y = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0), MaxValueValidator(1)])
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]


class ProductVariant(models.Model):
    """One colour in one size: the thing that is actually stocked and sold. Its stock is in inventory.InventoryRecord."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="variants")
    colour = models.ForeignKey(ProductColour, on_delete=models.CASCADE, related_name="variants")
    size = models.CharField(max_length=20)
    size_position = models.PositiveSmallIntegerField(default=0)
    sku = models.CharField(max_length=40, unique=True)
    planned_stock = models.PositiveIntegerField(null=True, blank=True, editable=False,
                                                help_text="Stock entered on a draft listing; written to inventory when it is first submitted.")

    class Meta:
        ordering = ["colour__position", "size_position"]
        constraints = [models.UniqueConstraint(fields=["colour", "size"], name="unique_size_per_colour")]

    def __str__(self):
        return self.sku

    @property
    def available(self) -> int:
        """Units that can be sold now, across locations. Stock itself lives in the inventory app."""
        return sum(r.on_hand - r.reserved for r in self.inventory_records.all())

    def clean(self):
        if self.colour_id and self.product_id and self.colour.product_id != self.product_id:
            raise ValidationError({"colour": "This colour belongs to another product."})


class ProductMeasurement(models.Model):
    """An optional garment measurement for one size, always stored in centimetres."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="measurements")
    size = models.CharField(max_length=20)
    name = models.CharField(max_length=40, help_text='e.g. "Chest" or "Length".')
    value_cm = models.DecimalField(max_digits=6, decimal_places=1, validators=[MinValueValidator(Decimal("0.1"))])
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]
        constraints = [models.UniqueConstraint(fields=["product", "size", "name"], name="unique_measurement")]


class Collection(TimeStampedModel):
    slug = models.SlugField(max_length=80, unique=True)
    title = models.CharField(max_length=100)
    intro = models.CharField(max_length=240, blank=True)
    photo_id = models.CharField(max_length=120, blank=True, help_text="Unsplash photograph id for the header.")
    focus = models.CharField(max_length=20, blank=True, help_text='CSS object-position, e.g. "50% 25%".')
    is_listed = models.BooleanField(default=True, help_text="Shown in the collections list. Unlisted ones feed homepage rows.")
    position = models.PositiveIntegerField(default=0)
    products = models.ManyToManyField(Product, through="CollectionItem", related_name="collections")
    is_seed = models.BooleanField(default=False)

    class Meta:
        ordering = ["position", "title"]

    def __str__(self):
        return self.title


class CollectionItem(models.Model):
    collection = models.ForeignKey(Collection, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="+")
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]
        constraints = [models.UniqueConstraint(fields=["collection", "product"], name="unique_collection_item")]


class LowRiskChange(models.TextChoices):
    DESCRIPTION = "description", "Description and material"
    TAGS = "tags", "Search tags"
    SHIPPING = "shipping", "Weight, package and dispatch time"
    MEASUREMENTS = "measurements", "Measurements and size chart"
    STOCK_SIZES = "sizes", "New sizes of an existing colour"


class ListingRules(models.Model):
    """Which low-risk edits send a live product back for review. Changes to the name, brand, category, department,
    type or colours always do; photos and prices have their own reviews. One row."""

    review_low_risk = models.JSONField(default=list, blank=True,
                                       help_text="Codes from LowRiskChange that need review again: " + ", ".join(LowRiskChange.values))
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = verbose_name_plural = "listing rules"

    @classmethod
    def current(cls) -> "ListingRules":
        return cls.objects.order_by("pk").first() or cls.objects.create()

    def needs_review(self, change: str) -> bool:
        return change in (self.review_low_risk or [])


class ProductViewDay(models.Model):
    """How many times a product page was opened on one day, for the most-viewed report. Staff and the seller's own visits are not counted."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="view_days")
    date = models.DateField(db_index=True)
    views = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-date"]
        constraints = [models.UniqueConstraint(fields=["product", "date"], name="one_view_count_per_product_day")]

    @classmethod
    def count(cls, product_id: int) -> None:
        from django.db.models import F
        from django.utils import timezone

        today = timezone.localdate()
        if not cls.objects.filter(product_id=product_id, date=today).update(views=F("views") + 1):
            obj, created = cls.objects.get_or_create(product_id=product_id, date=today, defaults={"views": 1})
            if not created:
                cls.objects.filter(pk=obj.pk).update(views=F("views") + 1)
