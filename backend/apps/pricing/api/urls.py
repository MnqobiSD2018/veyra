from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("requests", views.PriceRequestViewSet, basename="price-request")
router.register("products", views.ProductPricingViewSet, basename="product-pricing")
router.register("markup-rules", views.MarkupRuleViewSet, basename="markup-rule")

#: Staff pricing tools, mounted at /api/v1/manage/pricing/.
manage_urls = router.urls

#: Seller pricing, mounted at /api/v1/seller/.
seller_urls = [path("products/<int:pk>/pricing/", views.SellerProductPricingView.as_view(), name="seller-product-pricing")]
