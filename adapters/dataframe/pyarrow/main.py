import datetime

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pa_csv
import pyarrow.dataset as ds
import pyarrow.parquet as pq
from loop import CUSTOMERS, ORDERS, ORDERS_CSV, serve
from pyarrow.compute import field


def read(*columns, where=None):
    """Ne lit que les colonnes utiles, et les lignes qui passent le filtre."""
    table = ds.dataset(ORDERS).to_table(columns=list(columns), filter=where)
    if "price" in columns:
        table = table.append_column("revenue", pc.multiply(table["quantity"], table["price"]))
    return table


def rows(table):
    return [list(row.values()) for row in table.to_pylist()]


def total(table):
    return pc.sum(table["revenue"]).as_py()


def filter(status, start, end):
    first, last = (
        pa.scalar(datetime.datetime.fromisoformat(day), pa.timestamp("us")) for day in (start, end)
    )
    period = (field("ordered_at") >= first) & (field("ordered_at") < last)
    kept = read("quantity", "price", where=(field("status") == status) & period)
    return [len(kept), total(kept)]


def group():
    result = read("country", "quantity", "price").group_by("country")
    result = result.aggregate([("country", "count"), ("quantity", "sum"), ("price", "mean")])
    result = result.select(["country", "country_count", "quantity_sum", "price_mean"])
    return rows(result.sort_by("country"))


def top(limit):
    known = read("customer_id", "quantity", "price", where=field("customer_id").is_valid())
    revenue = known.group_by("customer_id").aggregate([("revenue", "sum")])
    best = pc.select_k_unstable(revenue, limit, sort_keys=[("revenue_sum", "descending")])
    return rows(revenue.take(best).select(["customer_id", "revenue_sum"]))


def join(country):
    orders = read("customer_id", "quantity", "price", where=field("country") == country)
    customers = pq.read_table(CUSTOMERS, columns=["customer_id", "segment"])
    joined = orders.join(customers, "customer_id", join_type="inner")
    revenue = joined.group_by("segment").aggregate([("revenue", "sum")])
    return rows(revenue.select(["segment", "revenue_sum"]).sort_by("segment"))


def latest():
    known = read("customer_id", "ordered_at", "quantity", "price", where=field("customer_id").is_valid())
    last = known.group_by("customer_id").aggregate([("ordered_at", "max")])
    kept = known.join(last, ["customer_id", "ordered_at"], ["customer_id", "ordered_at_max"], "inner")
    return [len(kept), total(kept)]


def distinct():
    seen = read("country", "customer_id").group_by("country").aggregate([("customer_id", "count_distinct")])
    return rows(seen.select(["country", "customer_id_count_distinct"]).sort_by("country"))


def pivot():
    statuses = ["cancelled", "paid", "pending", "refunded"]
    cells = pc.PivotWiderOptions(statuses, unexpected_key_behavior="raise")
    totals = read("country", "status", "quantity", "price").group_by(["country", "status"])
    totals = totals.aggregate([("revenue", "sum")])
    table = totals.group_by("country").aggregate([(["status", "revenue_sum"], "pivot_wider", cells)])
    return [
        [line["country"], *list(line.values())[1].values()] for line in table.sort_by("country").to_pylist()
    ]


def rolling(status, limit):
    orders = read("ordered_at", "quantity", "price", where=field("status") == status)
    orders = orders.append_column("day", orders["ordered_at"].cast(pa.date32(), safe=False))
    daily = orders.group_by("day").aggregate([("revenue", "sum")]).sort_by("day")
    # Pas de moyenne mobile dans Arrow : on soustrait deux cumuls décalés de 7 jours.
    running = pa.concat_arrays([pa.array([0.0]), pc.cumulative_sum(daily["revenue_sum"]).combine_chunks()])
    average = pc.divide(pc.subtract(running[7:], running[:-7]), 7)
    best = pc.select_k_unstable(average, limit, sort_keys=[("", "descending")])
    days = daily["day"].combine_chunks()[6:]
    return [
        [str(day), value]
        for day, value in zip(days.take(best).to_pylist(), average.take(best).to_pylist(), strict=True)
    ]


def text(limit):
    emails = pq.read_table(CUSTOMERS, columns=["email"])["email"]
    domain = pc.list_element(pc.split_pattern(emails, "@"), 1)
    count = pa.table({"domain": domain}).group_by("domain").aggregate([("domain", "count")])
    best = count.sort_by([("domain_count", "descending"), ("domain", "ascending")])[:limit]
    return rows(best.select(["domain", "domain_count"]))


def csv(status):
    options = pa_csv.ConvertOptions(include_columns=["status", "quantity", "price"])
    kept = pa_csv.read_csv(ORDERS_CSV, convert_options=options).filter(field("status") == status)
    return [len(kept), pc.sum(pc.multiply(kept["quantity"], kept["price"])).as_py()]


serve(filter, group, top, join, latest, distinct, pivot, rolling, text, csv)
