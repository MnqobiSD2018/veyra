from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cart import services as cart
from apps.cart.api.views import AddedSerializer, cart_response
from apps.catalogue.api.serializers import ProductCardSerializer
from apps.catalogue.services import storefront_products, with_details

from .. import services

csrf = method_decorator(csrf_protect, name="dispatch")


class WishlistSerializer(serializers.Serializer):
    ids = serializers.ListField(child=serializers.CharField(), help_text="Every saved product, newest first, on sale or not.")
    products = ProductCardSerializer(many=True, help_text="The saved products that are on sale now.")


def wishlist_response(request, status=200):
    ids = list(services.items(request).values_list("product_id", flat=True))
    live = {p.pk: p for p in with_details(storefront_products().filter(pk__in=ids))}
    return Response(WishlistSerializer({"ids": [str(i) for i in ids], "products": [live[i] for i in ids if i in live]}).data,
                    status=status)


class SaveSerializer(serializers.Serializer):
    product_id = serializers.CharField(max_length=20)


class MoveSerializer(serializers.Serializer):
    colour = serializers.CharField(max_length=60)
    size = serializers.CharField(max_length=20)
    quantity = serializers.IntegerField(min_value=1, max_value=cart.MAX_PER_LINE, default=1)


@csrf
class WishlistView(APIView):
    """Saved products. Pieces that go off sale stay saved and come back if they return."""

    permission_classes = [AllowAny]

    @extend_schema(responses=WishlistSerializer)
    def get(self, request):
        return wishlist_response(request)

    @extend_schema(request=SaveSerializer, responses={201: WishlistSerializer})
    def post(self, request):
        body = SaveSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        services.save(request, cart.find_product(body.validated_data["product_id"]))
        return wishlist_response(request, status=201)


@csrf
class WishlistItemView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses=WishlistSerializer)
    def delete(self, request, product_id):
        if not services.remove(request, product_id):
            raise NotFound("That piece isn’t in your wishlist.")
        return wishlist_response(request)


@csrf
class MoveToBagView(APIView):
    """Put a saved piece in the bag in the chosen colour and size, and take it off the wishlist."""

    permission_classes = [AllowAny]

    @extend_schema(request=MoveSerializer, responses={201: AddedSerializer})
    def post(self, request, product_id):
        if not services.items(request).filter(product_id=product_id).exists():
            raise NotFound("That piece isn’t in your wishlist.")
        body = MoveSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        added = cart.add(cart.cart_for(request, create=True), str(product_id), d["colour"], d["size"], d["quantity"])
        services.remove(request, product_id)
        return cart_response(request, status=201, added=added)
