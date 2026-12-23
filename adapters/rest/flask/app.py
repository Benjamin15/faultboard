"""L'API avec Flask. Pydantic valide les commandes, requests appelle la dépendance."""

import os
from typing import Annotated

import requests
from flask import Flask, jsonify, request
from pydantic import BaseModel, Field, ValidationError
from requests.adapters import HTTPAdapter

UPSTREAM = os.environ["FB_UPSTREAM"]

app = Flask(__name__)
session = requests.Session()
session.mount("http://", HTTPAdapter(pool_maxsize=32))


class Item(BaseModel):
    sku: Annotated[str, Field(min_length=1)]
    quantity: Annotated[int, Field(ge=1, le=1000)]
    price_cents: Annotated[int, Field(ge=0, le=1_000_000)]


class Order(BaseModel):
    customer: Annotated[str, Field(min_length=1, max_length=64)]
    items: Annotated[list[Item], Field(min_length=1, max_length=100)]


@app.get("/health")
def health():
    return jsonify(status="ok")


@app.post("/orders")
def create_order():
    order = Order.model_validate_json(request.get_data())
    total = sum(item.quantity * item.price_cents for item in order.items)
    count = sum(item.quantity for item in order.items)
    return jsonify(customer=order.customer, count=count, total_cents=total), 201


@app.errorhandler(ValidationError)
def refuse(error):
    return jsonify(error=error.errors(include_url=False, include_context=False, include_input=False)), 422


@app.get("/products/<product_id>")
def read_product(product_id):
    response = session.get(f"{UPSTREAM}/products/{product_id}", timeout=30)
    response.raise_for_status()
    product = response.json()
    return jsonify(**product, price_with_tax_cents=product["price_cents"] * 6 // 5)
