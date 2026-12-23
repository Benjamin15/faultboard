"""L'API avec FastAPI, entièrement asynchrone."""

import os
from contextlib import asynccontextmanager
from typing import Annotated

import aiohttp
from fastapi import FastAPI
from pydantic import BaseModel, Field


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Sans limite de connexions : par défaut, aiohttp n'en ouvre que 100 à la fois.
    connector = aiohttp.TCPConnector(limit=0)
    async with aiohttp.ClientSession(os.environ["FB_UPSTREAM"], connector=connector) as client:
        app.state.upstream = client
        yield


app = FastAPI(lifespan=lifespan)


class Item(BaseModel):
    sku: Annotated[str, Field(min_length=1)]
    quantity: Annotated[int, Field(ge=1, le=1000)]
    price_cents: Annotated[int, Field(ge=0, le=1_000_000)]


class Order(BaseModel):
    customer: Annotated[str, Field(min_length=1, max_length=64)]
    items: Annotated[list[Item], Field(min_length=1, max_length=100)]


class Receipt(BaseModel):
    customer: str
    count: int
    total_cents: int


class Product(BaseModel):
    id: str
    name: str
    price_cents: int
    price_with_tax_cents: int


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/orders", status_code=201)
async def create_order(order: Order) -> Receipt:
    return Receipt(
        customer=order.customer,
        count=sum(item.quantity for item in order.items),
        total_cents=sum(item.quantity * item.price_cents for item in order.items),
    )


@app.get("/products/{product_id}")
async def read_product(product_id: str) -> Product:
    async with app.state.upstream.get(f"/products/{product_id}") as response:
        response.raise_for_status()
        product = await response.json()
    return Product(**product, price_with_tax_cents=product["price_cents"] * 6 // 5)
