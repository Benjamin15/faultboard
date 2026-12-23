import dask
import dask.dataframe as dd
from loop import CUSTOMERS, ORDERS, ORDERS_CSV, serve

dask.config.set(temporary_directory="/scratch")


def read(*columns):
    # Un morceau par groupe de lignes du fichier, pour que les processeurs se partagent le travail.
    orders = dd.read_parquet(ORDERS, columns=list(columns), split_row_groups=True)
    if "price" in columns:
        orders["revenue"] = orders["quantity"] * orders["price"]
    return orders


def rows(series):
    return [[key, value] for key, value in zip(series.index.tolist(), series.tolist(), strict=True)]


def filter(status, start, end):
    orders = read("status", "ordered_at", "quantity", "price")
    kept = orders[
        (orders["status"] == status) & (orders["ordered_at"] >= start) & (orders["ordered_at"] < end)
    ]
    count, total = dask.compute(kept["revenue"].count(), kept["revenue"].sum())
    return [int(count), float(total)]


def group():
    grouped = read("country", "quantity", "price").groupby("country")
    result = grouped.agg({"quantity": ["size", "sum"], "price": "mean"}).compute().sort_index()
    return [
        [country, int(n), int(quantity), float(price)] for country, n, quantity, price in result.itertuples()
    ]


def top(limit):
    revenue = read("customer_id", "quantity", "price").groupby("customer_id")["revenue"].sum()
    return [[int(customer), float(total)] for customer, total in revenue.nlargest(limit).compute().items()]


def join(country):
    orders = read("customer_id", "country", "quantity", "price")
    customers = dd.read_parquet(CUSTOMERS, columns=["customer_id", "segment"])
    merged = orders[orders["country"] == country].merge(customers, on="customer_id")
    return rows(merged.groupby("segment")["revenue"].sum().compute().sort_index())


def latest():
    orders = read("customer_id", "ordered_at", "quantity", "price").dropna(subset=["customer_id"])
    last = orders.groupby("customer_id")[["ordered_at"]].max().reset_index()
    kept = orders.merge(last, on=["customer_id", "ordered_at"])
    count, total = dask.compute(kept["revenue"].count(), kept["revenue"].sum())
    return [int(count), float(total)]


def distinct():
    return rows(
        read("country", "customer_id").groupby("country")["customer_id"].nunique().compute().sort_index()
    )


def pivot():
    revenue = read("country", "status", "quantity", "price").groupby(["country", "status"])["revenue"].sum()
    table = revenue.compute().unstack("status").sort_index()
    return [[country, *map(float, line)] for country, line in zip(table.index, table.to_numpy(), strict=True)]


def rolling(status, limit):
    orders = read("status", "ordered_at", "quantity", "price")
    orders = orders[orders["status"] == status]
    # Il reste au plus 365 jours : la suite tient sans peine dans un dataframe pandas.
    daily = orders.groupby(orders["ordered_at"].dt.floor("D"))["revenue"].sum().compute().sort_index()
    best = daily.rolling(7).mean().nlargest(limit)
    return [[str(day.date()), float(average)] for day, average in best.items()]


def text(limit):
    emails = dd.read_parquet(CUSTOMERS, columns=["email"])["email"]
    count = emails.str.split("@", n=1, expand=True)[1].value_counts().compute()
    count = count.rename_axis("domain").reset_index(name="count")
    best = count.sort_values(["count", "domain"], ascending=[False, True]).head(limit)
    return [[domain, int(n)] for domain, n in zip(best["domain"], best["count"], strict=True)]


def csv(status):
    orders = dd.read_csv(ORDERS_CSV, usecols=["status", "quantity", "price"])
    kept = orders[orders["status"] == status]
    count, total = dask.compute(kept["price"].count(), (kept["quantity"] * kept["price"]).sum())
    return [int(count), float(total)]


serve(filter, group, top, join, latest, distinct, pivot, rolling, text, csv)
