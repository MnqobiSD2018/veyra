from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

customer = SimpleRouter()
customer.register("", views.OrderViewSet, basename="order")

manage = SimpleRouter()
manage.register("", views.ManageOrderViewSet, basename="manage-order")

seller = SimpleRouter()
seller.register("orders", views.SellerOrderViewSet, basename="seller-order")

checkout_urls = [
    path("", views.CheckoutView.as_view(), name="checkout"),
    path("options/", views.CheckoutOptionsView.as_view(), name="checkout-options"),
    path("quote/", views.CheckoutQuoteView.as_view(), name="checkout-quote"),
]
order_urls = [path("track/", views.TrackOrderView.as_view(), name="order-track"), *customer.urls]
manage_urls = manage.urls
seller_urls = seller.urls
