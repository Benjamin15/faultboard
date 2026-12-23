import os

import polars as pl
from loop import CUSTOMERS, ORDERS, ORDERS_CSV, serve
from polars import col

ENGINE = os.environ.get("POLARS_ENGINE", "auto")  # ou "streaming", qui traite par morceaux
REVENUE = (col("quantity") * col("price")).alias("revenue")


def orders():
    return pl.scan_parquet(ORDERS).with_columns(REVENUE)


def known():
    return orders().filter(col("customer_id").is_not_null())


def rows(query):
    return [list(row) for row in query.collect(engine=ENGINE).iter_rows()]


def filter(status, start, end):
    first, last = (pl.lit(day).str.to_datetime("%Y-%m-%d", time_unit="us") for day in (start, end))
    kept = orders().filter(col("status") == status, col("ordered_at") >= first, col("ordered_at") < last)
    return rows(kept.select(pl.len(), col("revenue").sum()))[0]


def group():
    columns = pl.len().alias("count"), col("quantity").sum(), col("price").mean()
    return rows(orders().group_by("country").agg(columns).sort("country"))


def top(limit):
    return rows(
        known()
        .group_by("customer_id")
        .agg(col("revenue").sum())
        .top_k(limit, by="revenue")
        .sort("revenue", descending=True)
    )


def join(country):
    customers = pl.scan_parquet(CUSTOMERS).select("customer_id", "segment")
    joined = orders().filter(col("country") == country).join(customers, on="customer_id")
    return rows(joined.group_by("segment").agg(col("revenue").sum()).sort("segment"))


def latest():
    last = known().group_by("customer_id").agg(col("revenue").sort_by("ordered_at").last())
    return rows(last.select(pl.len(), col("revenue").sum()))[0]


def distinct():
    return rows(known().group_by("country").agg(col("customer_id").n_unique()).sort("country"))


def pivot():
    statuses = ("cancelled", "paid", "pending", "refunded")
    cells = [col("revenue").filter(col("status") == status).sum().alias(status) for status in statuses]
    return rows(orders().group_by("country").agg(cells).sort("country"))


def rolling(status, limit):
    daily = (
        orders()
        .filter(col("status") == status)
        .group_by(col("ordered_at").dt.date().alias("day"))
        .agg(col("revenue").sum())
        .sort("day")
        .select("day", col("revenue").rolling_mean(7).alias("average"))
        .drop_nulls()
        .sort("average", descending=True)
        .head(limit)
    )
    return rows(daily.with_columns(col("day").dt.to_string()))


def text(limit):
    domain = col("email").str.split("@").list.get(1).alias("domain")
    count = pl.scan_parquet(CUSTOMERS).group_by(domain).agg(pl.len().alias("count"))
    return rows(count.sort("count", "domain", descending=[True, False]).head(limit))


def csv(status):
    kept = pl.scan_csv(ORDERS_CSV).filter(col("status") == status)
    return rows(kept.select(pl.len(), REVENUE.sum()))[0]


serve(filter, group, top, join, latest, distinct, pivot, rolling, text, csv)
