"""L'API avec Django REST Framework."""

import os

import requests
from django.urls import path
from requests.adapters import HTTPAdapter
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

UPSTREAM = os.environ["FB_UPSTREAM"]
session = requests.Session()
session.mount("http://", HTTPAdapter(pool_maxsize=32))


class ItemSerializer(serializers.Serializer):
    sku = serializers.CharField()
    quantity = serializers.IntegerField(min_value=1, max_value=1000)
    price_cents = serializers.IntegerField(min_value=0, max_value=1_000_000)


class OrderSerializer(serializers.Serializer):
    customer = serializers.CharField(max_length=64)
    items = ItemSerializer(many=True, allow_empty=False, max_length=100)


@api_view(["GET"])
def health(request):
    return Response({"status": "ok"})


@api_view(["POST"])
def create_order(request):
    serializer = OrderSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    order = serializer.validated_data
    count = sum(item["quantity"] for item in order["items"])
    total = sum(item["quantity"] * item["price_cents"] for item in order["items"])
    return Response({"customer": order["customer"], "count": count, "total_cents": total}, status=201)


@api_view(["GET"])
def read_product(request, product_id):
    response = session.get(f"{UPSTREAM}/products/{product_id}", timeout=30)
    response.raise_for_status()
    product = response.json()
    return Response(product | {"price_with_tax_cents": product["price_cents"] * 6 // 5})


urlpatterns = [
    path("health", health),
    path("orders", create_order),
    path("products/<str:product_id>", read_product),
]
