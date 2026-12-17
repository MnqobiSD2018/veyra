"""
Public-facing content that VEYRA's team changes without touching the React code: the announcement bar, the homepage
hero, banners, the "Shop by category" tiles, FAQs, the information and legal pages, contact details and newsletter
sign-ups. Product collections are managed in the catalogue.

A photo field holds either an uploaded image's key (/media/content/…, made by apps/content/images.py) or the id of
one of the sample photographs the site shipped with.
"""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


PHOTO_HELP = "An uploaded image (/media/content/…) or a sample photograph's id. Upload a new one with the field below."


class Scheduled(models.Model):
    is_active = models.BooleanField(default=True)
    starts_at = models.DateTimeField(null=True, blank=True, help_text="Leave empty to show it straight away.")
    ends_at = models.DateTimeField(null=True, blank=True, help_text="Leave empty to keep showing it.")
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        abstract = True

    @classmethod
    def live(cls, now=None):
        now = now or timezone.now()
        return cls.objects.filter(Q(starts_at__isnull=True) | Q(starts_at__lte=now), Q(ends_at__isnull=True) | Q(ends_at__gt=now),
                                  is_active=True)


class Announcement(Scheduled):
    text = models.CharField(max_length=120)
    link = models.CharField(max_length=200, blank=True, help_text="Optional: a page on the site, like /the-2-edit.")
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return self.text


class Hero(Scheduled):
    """The homepage's opening photograph. The newest one that is live is shown."""

    name = models.CharField(max_length=80, help_text="For your team only, e.g. “Summer 2027”.")
    headline = models.CharField(max_length=80, help_text="One line per row of the large headline, e.g. FASHION, / REDEFINED.")
    subheading = models.CharField(max_length=160, blank=True)
    photo = models.CharField(max_length=200, help_text=PHOTO_HELP)
    photo_alt = models.CharField(max_length=200, help_text="Describe the photograph for people who can’t see it.")
    focus = models.CharField(max_length=40, blank=True, help_text="Which part of the photo to keep on narrow screens, e.g. 60% 0%.")
    primary_label = models.CharField(max_length=30, default="Shop now")
    primary_link = models.CharField(max_length=200, default="/shop")
    secondary_label = models.CharField(max_length=30, blank=True)
    secondary_link = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = [models.F("starts_at").desc(nulls_last=True), "-id"]
        verbose_name_plural = "heroes"

    def __str__(self):
        return self.name


class Placement(models.TextChoices):
    HOME_EDITORIAL = "home_editorial", "Homepage editorial (large photo)"
    HOME_PROMO = "home_promo", "Homepage promotion strip"


class Tone(models.TextChoices):
    INK = "ink", "Black"
    CHAMPAGNE = "champagne", "Champagne"
    IVORY = "ivory", "Ivory"


class Banner(Scheduled):
    placement = models.CharField(max_length=20, choices=Placement.choices)
    headline = models.CharField(max_length=80, help_text="For the editorial banner, one line per row.")
    text = models.CharField(max_length=240, blank=True)
    photo = models.CharField(max_length=200, blank=True, help_text=PHOTO_HELP + " Needed for the editorial banner.")
    photo_alt = models.CharField(max_length=200, blank=True)
    focus = models.CharField(max_length=40, blank=True)
    link_label = models.CharField(max_length=30, blank=True)
    link = models.CharField(max_length=200, blank=True)
    tone = models.CharField(max_length=10, choices=Tone.choices, default=Tone.INK, help_text="The promotion strip’s colour.")
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["placement", "position", "-id"]

    def __str__(self):
        return f"{self.get_placement_display()}: {self.headline}"


class CategoryTile(models.Model):
    """The seven "Shop by category" tiles on the homepage, in order. The first two are the large ones."""

    position = models.PositiveSmallIntegerField(unique=True)
    title = models.CharField(max_length=40)
    link = models.CharField(max_length=200, help_text="A page on the site, like /women.")
    photo = models.CharField(max_length=200, help_text=PHOTO_HELP)
    focus = models.CharField(max_length=40, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["position"]

    def __str__(self):
        return f"{self.position}. {self.title}"


class FaqTopic(models.TextChoices):
    ORDERS = "orders", "Orders"
    DELIVERY = "delivery", "Delivery"
    PAYMENTS = "payments", "Payments"
    RETURNS = "returns", "Returns"
    SIZING = "sizing", "Sizes"
    ACCOUNT = "account", "Your account"
    SELLING = "selling", "Selling on VEYRA"


class Faq(models.Model):
    topic = models.CharField(max_length=10, choices=FaqTopic.choices)
    question = models.CharField(max_length=200)
    answer = models.TextField()
    position = models.PositiveSmallIntegerField(default=0)
    is_published = models.BooleanField(default=True)
    on_support_page = models.BooleanField(default=False, help_text="Also show it on the Customer Support page.")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["position", "id"]
        verbose_name = "FAQ"

    def __str__(self):
        return self.question


class PageLayout(models.TextChoices):
    SECTIONS = "sections", "Headed sections"
    FAQS = "faqs", "Questions and answers (from FAQs)"


class Page(models.Model):
    """An information or legal page at /info/<slug>. Each publish keeps a numbered copy (PageVersion)."""

    slug = models.SlugField(unique=True)
    title = models.CharField(max_length=80)
    intro = models.CharField(max_length=300)
    layout = models.CharField(max_length=10, choices=PageLayout.choices, default=PageLayout.SECTIONS)
    sections = models.JSONField(default=list, blank=True, help_text='A list of {"heading": "…", "text": "…"}. Blank lines in text start a new paragraph.')
    photo = models.CharField(max_length=200, blank=True, help_text="Optional wide photograph under the introduction.")
    photo_alt = models.CharField(max_length=200, blank=True)
    contact_form = models.BooleanField(default=False, help_text="Show the contact form at the bottom.")
    position = models.PositiveSmallIntegerField(default=0, help_text="Order in the side menu.")
    is_published = models.BooleanField(default=True)
    version = models.PositiveIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return self.title


class PageVersion(models.Model):
    page = models.ForeignKey(Page, on_delete=models.CASCADE, related_name="versions")
    version = models.PositiveIntegerField()
    title = models.CharField(max_length=80)
    intro = models.CharField(max_length=300)
    sections = models.JSONField(default=list)
    saved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    saved_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version"]
        constraints = [models.UniqueConstraint(fields=["page", "version"], name="one_copy_per_page_version")]


class ContactDetails(models.Model):
    """Shown on the Contact page. One row."""

    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=40, blank=True)
    whatsapp = models.CharField(max_length=40, blank=True)
    address = models.CharField(max_length=200, blank=True)
    hours = models.CharField(max_length=120, blank=True, help_text="e.g. Monday to Friday, 8 am to 5 pm")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "contact details"

    @classmethod
    def current(cls) -> "ContactDetails":
        return cls.objects.order_by("pk").first() or cls.objects.create()


class Subscriber(models.Model):
    """A newsletter sign-up. Counted only once the person confirms from the email we send; VEYRA has no newsletter
    sender yet, so this is the list a future one would use."""

    email = models.EmailField(unique=True)
    source = models.CharField(max_length=20, default="footer")
    token_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    unsubscribed_at = models.DateTimeField(null=True, blank=True)


class ContentImage(models.Model):
    key = models.CharField(max_length=120, unique=True)
    alt = models.CharField(max_length=200, blank=True)
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.key
