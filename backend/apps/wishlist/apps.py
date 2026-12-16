from django.apps import AppConfig


class WishlistConfig(AppConfig):
    name = "apps.wishlist"
    label = "wishlist"
    verbose_name = "Wishlist"

    def ready(self):
        from django.contrib.auth.signals import user_logged_in

        from .services import merge_guest_into_user

        user_logged_in.connect(merge_guest_into_user, dispatch_uid="wishlist.merge_guest")
