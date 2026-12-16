from django.apps import AppConfig


class CartConfig(AppConfig):
    name = "apps.cart"
    label = "cart"
    verbose_name = "Cart"

    def ready(self):
        from django.contrib.auth.signals import user_logged_in

        from .services import merge_guest_into_user

        user_logged_in.connect(merge_guest_into_user, dispatch_uid="cart.merge_guest")
