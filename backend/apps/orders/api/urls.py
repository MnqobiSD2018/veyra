from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

customer = SimpleRouter()
customer.register("", views.OrderViewSet, basename="order")

manage = SimpleRouter()
manage.register("", views.ManageOrderViewSet, basename="manage-order")

manage_extra = SimpleRouter()
manage_extra.register("issues", views.ManageIssueViewSet, basename="manage-issue")
manage_extra.register("refunds", views.ManageRefundViewSet, basename="manage-refund")

seller = SimpleRouter()
seller.register("orders", views.SellerOrderViewSet, basename="seller-order")

checkout_urls = [
    path("", views.CheckoutView.as_view(), name="checkout"),
    path("options/", views.CheckoutOptionsView.as_view(), name="checkout-options"),
    path("quote/", views.CheckoutQuoteView.as_view(), name="checkout-quote"),
]
order_urls = [path("track/", views.TrackOrderView.as_view(), name="order-track"),
              path("track/report/", views.TrackReportView.as_view(), name="order-track-report"), *customer.urls]
manage_urls = manage.urls
manage_extra_urls = manage_extra.urls
seller_urls = seller.urls
