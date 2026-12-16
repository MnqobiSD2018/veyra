from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalogue.api.serializers import ProductCardSerializer

from .. import services

# Guests have bags too. DRF only checks CSRF for signed-in users, so the bag checks it for everyone.
csrf = method_decorator(csrf_protect, name="dispatch")


class LineSerializer(serializers.Serializer):
    id = serializers.IntegerField(source="item.pk")
    product_id = serializers.CharField(source="product.pk")
    colour = serializers.CharField(source="item.variant.colour.name")
    size = serializers.CharField(source="item.variant.size")
    sku = serializers.CharField(source="item.variant.sku")
    quantity = serializers.IntegerField(source="item.quantity")
    unit_price = serializers.DecimalField(max_digits=10, decimal_places=2, coerce_to_string=False)
    line_total = serializers.DecimalField(max_digits=12, decimal_places=2, coerce_to_string=False)
    available = serializers.IntegerField(help_text="The most this line can hold now.")
    product = ProductCardSerializer()


class CartSerializer(serializers.Serializer):
    lines = LineSerializer(many=True)
    count = serializers.IntegerField()
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2, coerce_to_string=False)
    currency = serializers.CharField(default="USD")
    notices = serializers.ListField(child=serializers.CharField(), help_text="Changes made since the bag was last shown. Show once.")


def cart_response(request, status=200, **extra):
    summary = services.check(services.cart_for(request))
    data = CartSerializer({"lines": summary.lines, "count": summary.count, "subtotal": summary.subtotal,
                           "notices": summary.notices}).data
    return Response({**data, **extra}, status=status)


class AddSerializer(serializers.Serializer):
    product_id = serializers.CharField(max_length=20)
    colour = serializers.CharField(max_length=60)
    size = serializers.CharField(max_length=20)
    quantity = serializers.IntegerField(min_value=1, max_value=services.MAX_PER_LINE, default=1)


class QuantitySerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=0, max_value=999)


class AddedSerializer(CartSerializer):
    added = serializers.IntegerField(help_text="How many were added: fewer than asked when stock ran short.")


@csrf
class CartView(APIView):
    """The shopper's bag, checked against current stock and prices every time it is read."""

    permission_classes = [AllowAny]

    @extend_schema(responses=CartSerializer)
    def get(self, request):
        return cart_response(request)

    @extend_schema(responses=CartSerializer)
    def delete(self, request):
        if cart := services.cart_for(request):
            services.clear(cart)
        return cart_response(request)


@csrf
class CartItemsView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(request=AddSerializer, responses={201: AddedSerializer})
    def post(self, request):
        """Add a colour and size. Adds as many as stock allows, up to the quantity asked; `added` says how many."""
        body = AddSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        added = services.add(services.cart_for(request, create=True), d["product_id"], d["colour"], d["size"], d["quantity"])
        return cart_response(request, status=201, added=added)


@csrf
class CartItemView(APIView):
    permission_classes = [AllowAny]

    def _cart(self, request):
        cart = services.cart_for(request)
        if cart is None:
            raise NotFound("That piece is no longer in your bag.")
        return cart

    @extend_schema(request=QuantitySerializer, responses=CartSerializer)
    def patch(self, request, pk):
        body = QuantitySerializer(data=request.data)
        body.is_valid(raise_exception=True)
        services.set_quantity(self._cart(request), pk, body.validated_data["quantity"])
        return cart_response(request)

    @extend_schema(responses=CartSerializer)
    def delete(self, request, pk):
        services.remove(self._cart(request), pk)
        return cart_response(request)
