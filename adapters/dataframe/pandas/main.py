import os

import pandas as pd
from loop import CUSTOMERS, ORDERS, ORDERS_CSV, serve

# "pyarrow" remplace les types de numpy par ceux d'Arrow, qui savent ranger un entier manquant.
TYPES = {"dtype_backend": os.environ["PANDAS_DTYPES"]} if "PANDAS_DTYPES" in os.environ else {}


def read(*columns):
    orders = pd.read_parquet(ORDERS, columns=list(columns), **TYPES)
    if "price" in columns:
        orders["revenue"] = orders["quantity"] * orders["price"]
    return orders


def rows(series):
    return [[key, value] for key, value in zip(series.index.tolist(), series.tolist(), strict=True)]


def filter(status, start, end):
    orders = read("status", "ordered_at", "quantity", "price")
    period = orders["ordered_at"].between(pd.Timestamp(start), pd.Timestamp(end), inclusive="left")
    kept = orders[(orders["status"] == status) & period]
    return [len(kept), float(kept["revenue"].sum())]


def group():
    result = (
        read("country", "quantity", "price")
        .groupby("country")
        .agg(count=("quantity", "size"), quantity=("quantity", "sum"), price=("price", "mean"))
    )
    return [[row.Index, int(row.count), int(row.quantity), float(row.price)] for row in result.itertuples()]


def top(limit):
    revenue = read("customer_id", "quantity", "price").groupby("customer_id")["revenue"].sum().nlargest(limit)
    return [[int(customer), float(total)] for customer, total in revenue.items()]


def join(country):
    orders = read("customer_id", "country", "quantity", "price")
    customers = pd.read_parquet(CUSTOMERS, columns=["customer_id", "segment"], **TYPES)
    merged = orders[orders["country"] == country].merge(customers, on="customer_id")
    return rows(merged.groupby("segment")["revenue"].sum())


def latest():
    orders = read("customer_id", "ordered_at", "quantity", "price")
    last = orders.loc[orders.groupby("customer_id")["ordered_at"].idxmax()]
    return [len(last), float(last["revenue"].sum())]


def distinct():
    return rows(read("country", "customer_id").groupby("country")["customer_id"].nunique())


def pivot():
    table = read("country", "status", "quantity", "price").pivot_table(
        index="country", columns="status", values="revenue", aggfunc="sum"
    )
    return [[country, *map(float, line)] for country, line in zip(table.index, table.to_numpy(), strict=True)]


def rolling(status, limit):
    orders = read("status", "ordered_at", "quantity", "price")
    daily = orders[orders["status"] == status].resample("D", on="ordered_at")["revenue"].sum()
    best = daily.astype("float64").rolling(7).mean().nlargest(limit)
    return [[str(day.date()), float(average)] for day, average in best.items()]


def text(limit):
    emails = pd.read_parquet(CUSTOMERS, columns=["email"], **TYPES)["email"]
    count = (
        emails.str.split("@", expand=True)[1].value_counts().rename_axis("domain").reset_index(name="count")
    )
    best = count.sort_values(["count", "domain"], ascending=[False, True]).head(limit)
    return [[domain, int(n)] for domain, n in zip(best["domain"], best["count"], strict=True)]


def csv(status):
    orders = pd.read_csv(ORDERS_CSV, usecols=["status", "quantity", "price"], **TYPES)
    kept = orders[orders["status"] == status]
    return [len(kept), float((kept["quantity"] * kept["price"]).sum())]


serve(filter, group, top, join, latest, distinct, pivot, rolling, text, csv)
