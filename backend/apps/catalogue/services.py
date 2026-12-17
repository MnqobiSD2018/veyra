"""Catalogue rules: the review workflow, what shoppers can see, search, filters and recommendations."""

import logging
import math
import re
import unicodedata
from dataclasses import dataclass

from django.conf import settings
from django.contrib.postgres.search import SearchQuery, SearchVector
from django.db import transaction
from django.db.models import BooleanField, Case, Exists, ExpressionWrapper, F, IntegerField, OuterRef, Prefetch, Q, QuerySet, Subquery, Sum, Value, When
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework.exceptions import APIException

from apps.inventory.models import InventoryRecord
from apps.pricing.models import PricingStatus, ProductPricing
from apps.sellers.services import approved as seller_approved

from .models import Collection, Product, ProductColour, ProductImage, ProductStatus, ProductVariant

log = logging.getLogger("veyra.catalogue")

LOW_STOCK = getattr(settings, "LOW_STOCK_THRESHOLD", 5)


# ---------------------------------------------------------------- review workflow

S = ProductStatus
#: action -> (statuses it can start from, status it leads to)
TRANSITIONS: dict[str, tuple[set[str], str]] = {
    "submit": ({S.DRAFT, S.REJECTED}, S.PENDING),
    "approve": ({S.PENDING}, S.APPROVED),
    "reject": ({S.PENDING, S.APPROVED}, S.REJECTED),
    "publish": ({S.APPROVED, S.ARCHIVED}, S.PUBLISHED),
    "archive": ({S.APPROVED, S.PUBLISHED}, S.ARCHIVED),
    "return_to_draft": ({S.REJECTED, S.ARCHIVED}, S.DRAFT),
}


class TransitionNotAllowed(APIException):
    status_code = 409
    default_code = "transition_not_allowed"


class IncompleteProduct(APIException):
    status_code = 400
    default_code = "incomplete_product"


def allowed_actions(product: Product) -> list[str]:
    return [a for a, (sources, _) in TRANSITIONS.items() if product.status in sources]


def missing_for_review(product: Product, *, waiting_photos_count: bool = False) -> list[str]:
    """What a product still needs before anyone can review it. When a seller submits, photos still being processed or
    reviewed count, because staff review them together with the product; approving needs approved photos."""
    from apps.imaging.models import PhotoStatus

    problems = []
    colours = list(product.colours.all())
    waiting = set()
    if waiting_photos_count:
        waiting = set(product.photos.exclude(status__in=[PhotoStatus.REJECTED, PhotoStatus.REMOVED, PhotoStatus.FAILED])
                      .values_list("colour_id", flat=True))
    if not colours:
        problems.append("Add at least one colour.")
    elif any(not c.images.exists() and c.pk not in waiting for c in colours):
        problems.append("Every colour needs at least one photograph.")
    if not product.variants.exists():
        problems.append("Add at least one size.")
    return problems


@transaction.atomic
def transition(product: Product, action: str, actor, note: str = "") -> Product:
    if action not in TRANSITIONS:
        raise TransitionNotAllowed(f"Unknown action “{action}”.")
    product = Product.objects.select_for_update().get(pk=product.pk)
    sources, target = TRANSITIONS[action]
    if product.status not in sources:
        raise TransitionNotAllowed(f"A product that is {product.get_status_display().lower()} cannot be {_past(action)}.")
    if action == "reject" and not note.strip():
        raise IncompleteProduct("Say why the product was rejected, so it can be fixed.")
    if action in {"submit", "approve", "publish"}:
        problems = missing_for_review(product, waiting_photos_count=action == "submit")
        if problems:
            raise IncompleteProduct(" ".join(problems))
    # Product review and pricing review are separate; a product goes on sale only when both are done.
    if action == "publish" and not ProductPricing.objects.filter(product=product, status=PricingStatus.APPROVED).exists():
        raise IncompleteProduct("Approve the price in Pricing before publishing.")
    if action in {"submit", "approve", "publish"} and product.seller_id and not seller_approved(product.seller):
        raise IncompleteProduct("This seller isn’t approved to sell, or their store is suspended.")

    now = timezone.now()
    product.status = target
    if action == "submit":
        product.submitted_at, product.review_note = now, ""
    elif action in {"approve", "reject"}:
        product.reviewed_at, product.reviewed_by, product.review_note = now, actor, note.strip() if action == "reject" else ""
    elif action == "publish":
        product.published_at = product.published_at or now
        product.archived_at = None
    elif action == "archive":
        product.archived_at = now
    product.save()
    log.info("product %s %s by user %s", product.style_code, _past(action), getattr(actor, "pk", None))
    if action == "submit":
        _commit_draft(product, actor)
    _tell(product, action, note.strip())
    if action == "approve":
        publish_if_ready(product, actor)
    return product


def _commit_draft(product: Product, actor) -> None:
    """A listing's first submission puts the stock it was created with into inventory and its supplier price to Pricing."""
    from apps.inventory import services as inventory
    from apps.pricing import services as pricing

    for v in product.variants.filter(planned_stock__isnull=False):
        inventory.set_initial_stock(inventory.record_for(v), v.planned_stock, actor, reason="Stock entered on the listing")
        v.planned_stock = None
        v.save(update_fields=["planned_stock"])
    if product.draft_supplier_price is not None:
        pricing.submit_supplier_price(product, product.draft_supplier_price, actor)
        Product.objects.filter(pk=product.pk).update(draft_supplier_price=None)
        product.draft_supplier_price = None


def publish_if_ready(product: Product, actor) -> bool:
    """A seller's product goes on sale as soon as both the product and its price are approved."""
    product.refresh_from_db()
    if (product.seller_id and product.status == S.APPROVED
            and ProductPricing.objects.filter(product=product, status=PricingStatus.APPROVED).exists()):
        try:
            with transaction.atomic():
                transition(product, "publish", actor)
        except (IncompleteProduct, TransitionNotAllowed) as e:  # e.g. the store was suspended meanwhile: it stays approved
            log.info("product %s approved but not published: %s", product.style_code, e)
            return False
        return True
    return False


def _tell(product: Product, action: str, note: str) -> None:
    from apps.notifications.services import backend, notify_seller, notify_staff

    if action == "submit" and product.seller_id:
        notify_staff("staff.product_review", title=f"Product to review: {product.name}",
                     body=f"{product.name} ({product.style_code}) was sent for review.",
                     link=backend(f"/django-admin/catalogue/product/{product.pk}/change/"), action="Review it")
    elif action == "approve" and product.seller_id:
        notify_seller("seller.product_approved", product.seller, title=f"{product.name} is approved",
                      body=f"VEYRA has approved {product.name} ({product.style_code}). It goes on sale once its price is approved too.",
                      link=f"/seller/products/{product.pk}", action="See the product")
    elif action == "reject" and product.seller_id:
        notify_seller("seller.product_rejected", product.seller, title=f"{product.name} needs changes",
                      body=f"VEYRA couldn’t approve {product.name} ({product.style_code}) yet:\n\n{note}",
                      link=f"/seller/products/{product.pk}", action="See the product")


def _past(action: str) -> str:
    return {"submit": "submitted", "approve": "approved", "reject": "rejected", "publish": "published",
            "archive": "archived", "return_to_draft": "returned to draft"}[action]


# ---------------------------------------------------------------- search index

def refresh_search_vector(product: Product) -> None:
    """Rebuild the stored search text. Call after a product, its colours or its category change."""
    p = Product.objects.select_related("brand", "category").get(pk=product.pk)
    kind = " ".join([p.product_type, p.category.name, p.category.get_group_display()])
    rest = " ".join([p.brand.name, p.get_department_display(), *p.colours.values_list("name", flat=True), p.material])

    def both(text, weight):
        text = fold(text)  # "Café" is indexed as "cafe", the way shoppers type it
        return SearchVector(Value(text), config="english", weight=weight) + SearchVector(Value(text), config="simple", weight=weight)

    Product.objects.filter(pk=p.pk).update(
        search_vector=both(p.name, "A") + both(kind, "B") + both(rest, "C") + SearchVector(Value(fold(p.description)), config="english", weight="D"))


def fold(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def search_terms(q: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", fold(q))[:8]


def _term(t: str, weights: str = "") -> SearchQuery:
    """A word prefix, optionally only in some parts of the product (A name, B type and category, C/D the rest)."""
    return SearchQuery(f"{t}:*{weights}", search_type="raw", config="english") | SearchQuery(f"{t}:*{weights}", search_type="raw", config="simple")


def search_query(terms: list[str]) -> SearchQuery | None:
    """Every term must start some word; "dresses" also finds "dress" through English stemming."""
    query = None
    for t in terms:
        query = _term(t) if query is None else query & _term(t)
    return query


def search_score(terms: list[str]):
    """Per word: 10 when it is in the name, 8 in what the piece is, both if both, otherwise 3 for the description and the rest."""
    total = Value(0)
    for t in terms:
        in_name, in_kind = Q(search_vector=_term(t, "A")), Q(search_vector=_term(t, "B"))
        total = total + Case(When(in_name & in_kind, then=18), When(in_name, then=10), When(in_kind, then=8), default=3)
    return total + Case(When(is_best_seller=True, then=1), default=0)


# ---------------------------------------------------------------- what shoppers see

def storefront_products() -> QuerySet[Product]:
    """Published products in active categories with an approved (not suspended) price, with their total stock."""
    # Available = on hand - reserved, summed over the shared inventory records (Step 4).
    stock = (InventoryRecord.objects.filter(variant__product=OuterRef("pk")).values("variant__product")
             .annotate(n=Sum(F("on_hand") - F("reserved"))).values("n"))
    # A seller's products are on sale only while VEYRA has approved the seller (not pending, refused or suspended).
    return (Product.objects.filter(status=ProductStatus.PUBLISHED, category__is_active=True,
                                   pricing__status=PricingStatus.APPROVED, price__isnull=False)
            .filter(Q(seller__isnull=True) | Q(seller__seller_profile__status="approved", seller__is_active=True))
            .annotate(stock_total=Coalesce(Subquery(stock, output_field=IntegerField()), 0))
            .annotate(has_stock=ExpressionWrapper(Q(stock_total__gt=0), output_field=BooleanField())))


def with_details(qs: QuerySet[Product]) -> QuerySet[Product]:
    return qs.select_related("brand", "category").prefetch_related(
        Prefetch("colours", queryset=ProductColour.objects.prefetch_related(Prefetch("images", queryset=ProductImage.objects.all()))),
        Prefetch("variants", queryset=ProductVariant.objects.select_related("colour").prefetch_related("inventory_records")
                 .order_by("size_position", "colour__position")),
    )


def stock_status(stock: int) -> str:
    return "sold-out" if stock <= 0 else "low-stock" if stock <= LOW_STOCK else "in-stock"


def _multi(params, key) -> list[str]:
    values = []
    for v in params.getlist(key):
        values += [x.strip() for x in v.split(",") if x.strip()]
    return values[:30]


def _number(params, key):
    try:
        n = float(params.get(key, ""))
        return n if math.isfinite(n) and n >= 0 else None
    except ValueError:
        return None


def _flag(params, key) -> bool:
    return params.get(key) in {"1", "true", "yes"}


@dataclass
class Listing:
    scope: QuerySet[Product]
    results: QuerySet[Product]
    ordered_ids: list[int] | None  # set when the order is computed in Python
    sort: str


#: The `collection` value for the $2 Edit: every piece with a live $2 deal.
TWO_DOLLAR_EDIT = "the-2-edit"

SORTS = {"recommended", "newest", "price-asc", "price-desc", "best-selling", "relevance"}


def apply_scope(qs: QuerySet[Product], params) -> tuple[QuerySet[Product], Collection | None, SearchQuery | None]:
    """The page a shopper is on: a department, a collection, a search. Facets are counted within this."""
    collection = None
    if dept := params.get("department"):
        qs = qs.filter(department=dept)
    if groups := _multi(params, "group"):
        qs = qs.filter(category__group__in=groups)
    if cat := params.get("category"):
        qs = qs.filter(Q(category__slug=cat) | Q(category__parent__slug=cat))
    if _flag(params, "new"):
        qs = qs.filter(is_new=True)
    if _flag(params, "sale"):
        # Marked-down pieces and flash sales. The $2 Edit has its own page, so the sale doesn't read as a clearance bin.
        qs = qs.filter(Q(compare_at_price__gt=F("price")) | Q(sale_price__isnull=False, deal_price__isnull=True))
    if _flag(params, "best_seller"):
        qs = qs.filter(is_best_seller=True)
    if _flag(params, "featured"):
        qs = qs.filter(is_featured=True)
    if ids := _multi(params, "ids"):
        # Product ids, or style codes such as VY-001 (bags and orders saved before Step 3 hold those).
        codes = [i.upper() for i in ids if not i.isdigit() and re.fullmatch(r"[A-Za-z0-9-]{1,20}", i)]
        qs = qs.filter(Q(pk__in=[int(i) for i in ids if i.isdigit()]) | Q(style_code__in=codes))
    if (slug := params.get("collection")) == TWO_DOLLAR_EDIT:
        qs = qs.filter(deal_price__isnull=False)
    elif slug:
        collection = Collection.objects.filter(slug=slug).first()
        qs = qs.filter(collections=collection) if collection else qs.none()
    query = None
    if "q" in params:
        terms = search_terms(params.get("q", ""))
        query = search_query(terms)
        qs = qs.filter(search_vector=query).annotate(score=search_score(terms)) if query is not None else qs.none()
    return qs, collection, query


def apply_filters(qs: QuerySet[Product], params) -> QuerySet[Product]:
    """The shopper's own narrowing within the page."""
    if types := _multi(params, "type"):
        qs = qs.filter(product_type__in=types)
    if sizes := _multi(params, "size"):
        qs = qs.filter(Exists(InventoryRecord.objects.filter(variant__product=OuterRef("pk"), variant__size__in=sizes, on_hand__gt=F("reserved"))))
    if colours := _multi(params, "colour"):
        qs = qs.filter(Exists(ProductColour.objects.filter(product=OuterRef("pk"), name__in=colours)))
    if brands := _multi(params, "brand"):
        qs = qs.filter(brand__name__in=brands)
    if (lo := _number(params, "min_price")) is not None:
        qs = qs.filter(effective_price__gte=lo)
    if (hi := _number(params, "max_price")) is not None:
        qs = qs.filter(effective_price__lte=hi)
    if _flag(params, "in_stock"):
        qs = qs.filter(stock_total__gt=0)
    return qs


def listing(params) -> Listing:
    from apps.promotions import offers  # promotions reads the catalogue, so import here

    scope, collection, query = apply_scope(offers.annotate(storefront_products()), params)
    results = apply_filters(scope, params)
    sort = params.get("sort") if params.get("sort") in SORTS else ("relevance" if query is not None else "recommended")

    if sort == "relevance" and query is not None:
        return Listing(scope, results.order_by("-score", "-units_sold", "-id"), None, sort)
    if sort == "newest":
        return Listing(scope, results.order_by(F("published_at").desc(nulls_last=True), "-id"), None, sort)
    if sort == "price-asc":
        return Listing(scope, results.order_by("effective_price", "-id"), None, sort)
    if sort == "price-desc":
        return Listing(scope, results.order_by("-effective_price", "-id"), None, sort)
    if sort == "best-selling":
        return Listing(scope, results.order_by("-units_sold", "-id"), None, sort)

    if collection is not None:
        # A collection is an edit: keep the order it was put together in, sold-out pieces last.
        position = collection.items.filter(product=OuterRef("pk")).values("position")[:1]
        ordered = results.annotate(pos=Subquery(position)).order_by("-has_stock", "pos")
        return Listing(scope, ordered, None, sort)
    rows = list(results.order_by("-has_stock", "-is_featured", "-merchandising_rank", "-id")
                .values_list("pk", "category__group"))
    return Listing(scope, results, weave(rows), sort)


def weave(rows: list[tuple[int, str]]) -> list[int]:
    """Two pieces of clothing, then one finishing piece, so a page reads as outfits rather than as a stockroom."""
    clothes = [pk for pk, g in rows if g == "clothing"]
    rest = [pk for pk, g in rows if g != "clothing"]
    out = []
    while clothes or rest:
        out += clothes[:2] + rest[:1]
        clothes, rest = clothes[2:], rest[1:]
    return out


SIZE_ORDER = ["XXS", "XS", "S", "M", "L", "XL", "XXL", "XXXL"]


def size_rank(s: str) -> tuple[int, float, str]:
    if s in SIZE_ORDER:
        return (0, SIZE_ORDER.index(s), s)
    m = re.match(r"[\d.]+", s)
    return (1, float(m.group()) if m else 9999, s)


def facets(scope: QuerySet[Product]) -> dict:
    ids = scope.values("pk")
    prices = list(scope.values_list("effective_price" if "effective_price" in scope.query.annotations else "price", flat=True))
    colours = {}
    for name, hex_ in ProductColour.objects.filter(product__in=ids).values_list("name", "hex").order_by("name"):
        colours.setdefault(name, hex_)
    sizes = set(ProductVariant.objects.filter(product__in=ids).values_list("size", flat=True)) - {"One size"}
    return {
        "type": sorted(set(scope.values_list("product_type", flat=True))),
        "size": sorted(sizes, key=size_rank),
        "colour": [{"name": n, "hex": h} for n, h in colours.items()],
        "brand": sorted(set(scope.values_list("brand__name", flat=True))),
        "price": [math.floor(min(prices) / 10) * 10, math.ceil(max(prices) / 10) * 10] if prices else [0, 0],
    }


def suggestions(q: str, limit: int = 5) -> list[str]:
    folded = " ".join(search_terms(q))
    if not folded:
        return []
    vocab: list[str] = []
    for value in storefront_products().order_by("-units_sold").values_list("product_type", "name"):
        for v in value:
            if v not in vocab:
                vocab.append(v)
    words = lambda v: re.findall(r"[a-z0-9]+", fold(v))  # noqa: E731
    hits = [v for v in vocab if any(w.startswith(folded) for w in words(v)) or folded in fold(v)]
    return hits[:limit]


# ---------------------------------------------------------------- recommendations

def _suits(a: Product, b: Product) -> bool:
    return "unisex" in (a.department, b.department) or a.department == b.department


def complete_the_look(product: Product, count: int = 4) -> list[Product]:
    """One in-stock piece from each other department of the store: an outfit, not more of the same."""
    order = ["clothing", "shoes", "bags", "jewellery", "watches", "accessories"]
    pool = list(storefront_products().filter(stock_total__gt=0).exclude(pk=product.pk).exclude(product_type="Sets")
                .select_related("category").order_by("id"))
    picks = []
    for group in order:
        if group == product.group:
            continue
        options = [p for p in pool if p.group == group and _suits(p, product)]
        if options:
            picks.append(options[product.pk % len(options)])
    return picks[:count]


def related(product: Product, count: int = 4) -> list[Product]:
    candidates = (storefront_products().filter(stock_total__gt=0).exclude(pk=product.pk)
                  .filter(Q(product_type=product.product_type) | Q(category__group=product.group) | Q(department=product.department))
                  .select_related("category"))
    price = float(product.price)

    def score(p):
        return ((5 if p.product_type == product.product_type else 0) + (3 if p.group == product.group else 0)
                + (2 if p.department == product.department else 0) - abs(float(p.price) - price) / 200)
    return sorted(candidates, key=lambda p: (-score(p), p.pk))[:count]
